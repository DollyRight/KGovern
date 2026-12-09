import assert from 'node:assert/strict'
import test from 'node:test'

import {
  OntologyCanvasController,
  type CanvasSchema,
  type LayoutSnapshot,
} from './canvasState.ts'

function sampleSchema(): CanvasSchema {
  return {
    ontology_id: 'demo_ont',
    version: '1.0.0',
    namespace: 'urn:kgovern:schema:demo_ont:',
    classes: [
      { id: 'Artifact', labels: { 'zh-CN': '制品', 'en-US': 'Artifact' } },
      { id: 'Check', parent: 'Artifact', labels: { 'zh-CN': '检验', 'en-US': 'Check' } },
      { id: 'Report', labels: { 'zh-CN': '报告', 'en-US': 'Report' } },
    ],
    relations: [
      { id: 'checked_by', source_class: 'Artifact', target_class: 'Check' },
      { id: 'summarized_in', source_class: 'Check', target_class: 'Report' },
    ],
  }
}

test('canvas defaults to readonly and dragging emits zero write events', () => {
  const writes: string[] = []
  const sharedLayout: LayoutSnapshot = {
    nodes: { Artifact: { x: 100, y: 100 }, Check: { x: 300, y: 100 }, Report: { x: 500, y: 100 } },
    collapsed: [],
    revision: 1,
  }
  const controller = new OntologyCanvasController(sampleSchema(), sharedLayout, {
    onProposalSubmit: () => {
      writes.push('proposal')
    },
    onSharedLayoutSave: () => {
      writes.push('layout')
    },
  })

  assert.equal(controller.mode, 'readonly')
  controller.dragNode('Artifact', { x: 180, y: 240 })
  assert.deepEqual(writes, [])
  assert.deepEqual(controller.getEffectivePosition('Artifact'), { x: 180, y: 240 })

  controller.resetPersonalLayout()
  assert.deepEqual(controller.getEffectivePosition('Artifact'), { x: 100, y: 100 })

  assert.throws(() => controller.addClass({ id: 'Blocked', labels: {} }), /readonly/)
  assert.deepEqual(writes, [])
})

test('edit mode drafts changes and emits proposal only on submit; layout save keeps ontology version', () => {
  let submittedReason = ''
  let submittedClasses: string[] = []
  let savedLayout: LayoutSnapshot | null = null

  const controller = new OntologyCanvasController(
    sampleSchema(),
    { nodes: { Artifact: { x: 80, y: 80 } }, collapsed: [], revision: 0 },
    {
      onProposalSubmit: (payload) => {
        submittedReason = payload.reason
        submittedClasses = payload.proposedSchema.classes.map((item) => item.id)
      },
      onSharedLayoutSave: (layout) => {
        savedLayout = layout
      },
    },
  )

  controller.dragNode('Artifact', { x: 220, y: 190 })
  const nextLayout = controller.saveSharedLayout()
  assert.equal(nextLayout.revision, 1)
  assert.deepEqual(savedLayout?.nodes.Artifact, { x: 220, y: 190 })
  assert.equal(controller.version, '1.0.0')
  assert.equal(submittedReason, '')

  controller.setMode('edit')
  controller.addClass({ id: 'Lot', labels: { 'zh-CN': '批次', 'en-US': 'Lot' } })
  controller.addRelation({ id: 'grouped_in', source_class: 'Artifact', target_class: 'Lot' })
  assert.equal(submittedReason, '')

  controller.submitProposal('add Lot class')
  assert.equal(submittedReason, 'add Lot class')
  assert.ok(submittedClasses.includes('Lot'))
})

test('focus neighborhood, search, and collapse filter visible graph elements', () => {
  const controller = new OntologyCanvasController(sampleSchema(), { nodes: {}, collapsed: [], revision: 0 })

  controller.focusNode('Artifact')
  assert.deepEqual(
    controller.visibleClasses().map((item) => item.id).sort(),
    ['Artifact', 'Check'],
  )

  controller.clearFocus()
  controller.setSearch('报告')
  assert.deepEqual(
    controller.visibleClasses().map((item) => item.id),
    ['Report'],
  )

  controller.setSearch('')
  controller.toggleCollapse('Artifact')
  assert.deepEqual(
    controller.visibleClasses().map((item) => item.id).sort(),
    ['Artifact', 'Report'],
  )
})
