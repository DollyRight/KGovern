<script setup lang="ts">
import { computed, ref } from 'vue'
import { VueFlow, type Edge, type Node } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/controls/dist/style.css'

import zhMessages from '../../../../locales/zh-CN/messages.json'
import enMessages from '../../../../locales/en-US/messages.json'
import {
  OntologyCanvasController,
  type CanvasSchema,
  type LayoutSnapshot,
  type ProposalDraftPayload,
} from './canvasState'

const props = defineProps<{
  schema: CanvasSchema
  sharedLayout: LayoutSnapshot
  locale?: 'zh-CN' | 'en-US'
}>()

const emit = defineEmits<{
  submitProposal: [payload: ProposalDraftPayload]
  saveLayout: [layout: LayoutSnapshot]
}>()

const messages = computed<Record<string, string>>(() =>
  props.locale === 'en-US' ? enMessages : zhMessages,
)

const tick = ref(0)
const searchInput = ref('')
const namespaceInput = ref('')
const selectedNodeId = ref<string | null>(null)
const newClassId = ref('')

const controller = new OntologyCanvasController(props.schema, props.sharedLayout, {
  onProposalSubmit: (payload) => emit('submitProposal', payload),
  onSharedLayoutSave: (layout) => emit('saveLayout', layout),
})

function refresh(): void {
  tick.value += 1
}

const mode = computed(() => {
  void tick.value
  return controller.mode
})

const flowNodes = computed<Node[]>(() => {
  void tick.value
  return controller.visibleClasses().map((cls, idx) => ({
    id: cls.id,
    position: controller.getEffectivePosition(cls.id, idx),
    data: { label: cls.labels[props.locale ?? 'zh-CN'] ?? cls.id },
  }))
})

const flowEdges = computed<Edge[]>(() => {
  void tick.value
  return controller.visibleRelations().map((rel) => ({
    id: `${rel.source_class}-${rel.id}-${rel.target_class}`,
    source: rel.source_class,
    target: rel.target_class,
    label: rel.id,
  }))
})

function toggleMode(): void {
  controller.setMode(controller.mode === 'readonly' ? 'edit' : 'readonly')
  refresh()
}

function handleNodeDragStop(event: { node: Node }): void {
  controller.dragNode(event.node.id, event.node.position)
  refresh()
}

function handleNodeClick(event: { node: Node }): void {
  selectedNodeId.value = event.node.id
  controller.focusNode(event.node.id)
  refresh()
}

function clearFocus(): void {
  selectedNodeId.value = null
  controller.clearFocus()
  refresh()
}

function updateSearch(): void {
  controller.setSearch(searchInput.value)
  refresh()
}

function updateNamespace(): void {
  controller.setNamespaceFilter(namespaceInput.value)
  refresh()
}

function addDraftClass(): void {
  const trimmed = newClassId.value.trim()
  if (!trimmed) return
  controller.addClass({ id: trimmed, labels: { 'zh-CN': trimmed, 'en-US': trimmed } })
  newClassId.value = ''
  refresh()
}

function submitChanges(): void {
  controller.submitProposal('canvas_edit')
  refresh()
}

function saveTeamLayout(): void {
  controller.saveSharedLayout()
  refresh()
}

function resetLayout(): void {
  controller.resetPersonalLayout()
  refresh()
}

function toggleCollapseSelected(): void {
  if (!selectedNodeId.value) return
  controller.toggleCollapse(selectedNodeId.value)
  refresh()
}
</script>

<template>
  <section class="ontology-canvas-shell">
    <header class="toolbar">
      <div class="meta">
        <strong>{{ messages['ontology.title'] }}</strong>
        <span class="badge">{{ mode === 'edit' ? messages['ontology.mode.edit'] : messages['ontology.mode.readonly'] }}</span>
        <span>{{ messages['ontology.status.version'] }}: {{ controller.version }}</span>
        <span>{{ messages['ontology.status.layout_revision'] }}: {{ controller.layoutRevision }}</span>
      </div>
      <div class="actions">
        <input
          v-model="searchInput"
          :placeholder="messages['ontology.search.placeholder']"
          @input="updateSearch"
        />
        <input
          v-model="namespaceInput"
          :placeholder="messages['ontology.filter.namespace']"
          @input="updateNamespace"
        />
        <button type="button" @click="toggleMode">
          {{ mode === 'edit' ? messages['ontology.action.toggle_readonly'] : messages['ontology.action.toggle_edit'] }}
        </button>
        <button type="button" @click="saveTeamLayout">{{ messages['ontology.action.save_shared_layout'] }}</button>
        <button type="button" @click="resetLayout">{{ messages['ontology.action.reset_layout'] }}</button>
        <button v-if="selectedNodeId" type="button" @click="toggleCollapseSelected">
          {{ messages['ontology.action.toggle_collapse'] }}
        </button>
        <button v-if="selectedNodeId" type="button" @click="clearFocus">
          {{ messages['ontology.action.clear_focus'] }}
        </button>
      </div>
      <div v-if="mode === 'edit'" class="edit-bar">
        <input v-model="newClassId" :placeholder="messages['ontology.action.add_class']" />
        <button type="button" @click="addDraftClass">{{ messages['ontology.action.add_class'] }}</button>
        <button type="button" :disabled="!controller.hasPendingChanges" @click="submitChanges">
          {{ messages['ontology.action.submit_proposal'] }}
        </button>
      </div>
    </header>

    <div class="flow-viewport">
      <VueFlow
        :nodes="flowNodes"
        :edges="flowEdges"
        :nodes-draggable="true"
        :nodes-connectable="mode === 'edit'"
        fit-view-on-init
        @node-drag-stop="handleNodeDragStop"
        @node-click="handleNodeClick"
      >
        <Background />
        <Controls />
      </VueFlow>
    </div>
  </section>
</template>

<style scoped>
.ontology-canvas-shell { display: flex; flex-direction: column; gap: 0.75rem; }
.toolbar { display: flex; flex-direction: column; gap: 0.5rem; padding: 0.75rem; border: 1px solid #cbd5e1; border-radius: 8px; }
.meta, .actions, .edit-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
.badge { padding: 0.15rem 0.5rem; border-radius: 999px; background: #e2e8f0; font-size: 0.85rem; }
.flow-viewport { height: 520px; border: 1px solid #cbd5e1; border-radius: 8px; overflow: hidden; }
</style>
