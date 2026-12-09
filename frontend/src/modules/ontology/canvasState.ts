export type CanvasMode = 'readonly' | 'edit'

export interface Point {
  x: number
  y: number
}

export interface CanvasClass {
  id: string
  parent?: string | null
  labels: Record<string, string>
}

export interface CanvasRelation {
  id: string
  source_class: string
  target_class: string
  labels?: Record<string, string>
}

export interface CanvasSchema {
  ontology_id: string
  version: string
  namespace: string
  classes: CanvasClass[]
  relations: CanvasRelation[]
}

export interface LayoutSnapshot {
  nodes: Record<string, Point>
  collapsed: string[]
  revision: number
}

export interface ProposalDraftPayload {
  ontologyId: string
  baseVersion: string
  reason: string
  proposedSchema: CanvasSchema
}

export interface CanvasCallbacks {
  onProposalSubmit?: (payload: ProposalDraftPayload) => void
  onSharedLayoutSave?: (layout: LayoutSnapshot) => void
}

export class OntologyCanvasController {
  mode: CanvasMode = 'readonly'
  private baseSchema: CanvasSchema
  private draftSchema: CanvasSchema
  private sharedLayout: LayoutSnapshot
  private personalPositions: Record<string, Point> = {}
  private collapsed: Set<string>
  private searchQuery = ''
  private namespaceFilter = ''
  private focusedNodeId: string | null = null
  private dirty = false
  private callbacks: CanvasCallbacks

  constructor(schema: CanvasSchema, sharedLayout: LayoutSnapshot, callbacks: CanvasCallbacks = {}) {
    this.baseSchema = structuredClone(schema)
    this.draftSchema = structuredClone(schema)
    this.sharedLayout = {
      nodes: structuredClone(sharedLayout.nodes),
      collapsed: [...sharedLayout.collapsed],
      revision: sharedLayout.revision,
    }
    this.collapsed = new Set(sharedLayout.collapsed)
    this.callbacks = callbacks
  }

  get version(): string {
    return this.baseSchema.version
  }

  get layoutRevision(): number {
    return this.sharedLayout.revision
  }

  get hasPendingChanges(): boolean {
    return this.dirty
  }

  get activeSchema(): CanvasSchema {
    return this.mode === 'edit' ? this.draftSchema : this.baseSchema
  }

  setMode(nextMode: CanvasMode): void {
    this.mode = nextMode
    if (nextMode === 'readonly') {
      this.draftSchema = structuredClone(this.baseSchema)
      this.dirty = false
    }
  }

  dragNode(nodeId: string, position: Point): void {
    this.personalPositions[nodeId] = { x: position.x, y: position.y }
  }

  getEffectivePosition(nodeId: string, index = 0): Point {
    if (this.personalPositions[nodeId]) {
      return { ...this.personalPositions[nodeId] }
    }
    if (this.sharedLayout.nodes[nodeId]) {
      return { ...this.sharedLayout.nodes[nodeId] }
    }
    return { x: 80 + (index % 4) * 240, y: 80 + Math.floor(index / 4) * 140 }
  }

  resetPersonalLayout(): void {
    this.personalPositions = {}
    this.collapsed = new Set(this.sharedLayout.collapsed)
  }

  saveSharedLayout(): LayoutSnapshot {
    const merged: Record<string, Point> = { ...this.sharedLayout.nodes }
    for (const [nodeId, point] of Object.entries(this.personalPositions)) {
      merged[nodeId] = { ...point }
    }
    this.sharedLayout = {
      nodes: merged,
      collapsed: [...this.collapsed],
      revision: this.sharedLayout.revision + 1,
    }
    this.personalPositions = {}
    const snapshot: LayoutSnapshot = {
      nodes: structuredClone(this.sharedLayout.nodes),
      collapsed: [...this.sharedLayout.collapsed],
      revision: this.sharedLayout.revision,
    }
    this.callbacks.onSharedLayoutSave?.(snapshot)
    return snapshot
  }

  addClass(item: CanvasClass): void {
    if (this.mode !== 'edit') {
      throw new Error('Cannot mutate ontology in readonly mode')
    }
    if (this.draftSchema.classes.some((existing) => existing.id === item.id)) {
      throw new Error(`Class '${item.id}' already exists`)
    }
    this.draftSchema.classes.push(structuredClone(item))
    this.dirty = true
  }

  addRelation(relation: CanvasRelation): void {
    if (this.mode !== 'edit') {
      throw new Error('Cannot mutate ontology in readonly mode')
    }
    this.draftSchema.relations.push(structuredClone(relation))
    this.dirty = true
  }

  submitProposal(reason: string): ProposalDraftPayload {
    if (this.mode !== 'edit') {
      throw new Error('Proposals can only be submitted from edit mode')
    }
    if (!this.dirty) {
      throw new Error('No pending ontology changes to submit')
    }
    const payload: ProposalDraftPayload = {
      ontologyId: this.baseSchema.ontology_id,
      baseVersion: this.baseSchema.version,
      reason,
      proposedSchema: structuredClone(this.draftSchema),
    }
    this.callbacks.onProposalSubmit?.(payload)
    this.dirty = false
    return payload
  }

  setSearch(query: string): void {
    this.searchQuery = query.trim().toLowerCase()
  }

  setNamespaceFilter(namespacePrefix: string): void {
    this.namespaceFilter = namespacePrefix.trim().toLowerCase()
  }

  focusNode(nodeId: string): void {
    this.focusedNodeId = nodeId
  }

  clearFocus(): void {
    this.focusedNodeId = null
  }

  toggleCollapse(nodeId: string): void {
    if (this.collapsed.has(nodeId)) {
      this.collapsed.delete(nodeId)
    } else {
      this.collapsed.add(nodeId)
    }
  }

  private hiddenByCollapse(): Set<string> {
    const hidden = new Set<string>()
    const childrenByParent = new Map<string, string[]>()
    for (const cls of this.activeSchema.classes) {
      if (cls.parent) {
        const list = childrenByParent.get(cls.parent) ?? []
        list.push(cls.id)
        childrenByParent.set(cls.parent, list)
      }
    }
    const stack = [...this.collapsed]
    while (stack.length > 0) {
      const current = stack.pop()!
      for (const child of childrenByParent.get(current) ?? []) {
        if (!hidden.has(child)) {
          hidden.add(child)
          stack.push(child)
        }
      }
    }
    return hidden
  }

  visibleClasses(): CanvasClass[] {
    const schema = this.activeSchema
    if (this.namespaceFilter && !schema.namespace.toLowerCase().includes(this.namespaceFilter)) {
      return []
    }
    const hidden = this.hiddenByCollapse()
    let allowed: Set<string> | null = null
    if (this.focusedNodeId) {
      allowed = new Set([this.focusedNodeId])
      for (const rel of schema.relations) {
        if (rel.source_class === this.focusedNodeId) allowed.add(rel.target_class)
        if (rel.target_class === this.focusedNodeId) allowed.add(rel.source_class)
      }
    }
    return schema.classes.filter((cls) => {
      if (hidden.has(cls.id)) return false
      if (allowed && !allowed.has(cls.id)) return false
      if (!this.searchQuery) return true
      const haystack = [cls.id, ...Object.values(cls.labels)].join(' ').toLowerCase()
      return haystack.includes(this.searchQuery)
    })
  }

  visibleRelations(): CanvasRelation[] {
    const visibleIds = new Set(this.visibleClasses().map((item) => item.id))
    return this.activeSchema.relations.filter(
      (rel) => visibleIds.has(rel.source_class) && visibleIds.has(rel.target_class),
    )
  }
}
