<script setup lang="ts">
import messages from '../../locales/zh-CN/messages.json'
import OntologyCanvas from './modules/ontology/OntologyCanvas.vue'
import type { CanvasSchema, LayoutSnapshot } from './modules/ontology/canvasState'

const initialSchema: CanvasSchema = {
  ontology_id: 'core',
  version: '1.0.0',
  namespace: 'urn:kgovern:schema:core:',
  classes: [
    { id: 'Entity', labels: { 'zh-CN': '实体基类', 'en-US': 'Base Entity' } },
    { id: 'Measurement', parent: 'Entity', labels: { 'zh-CN': '测量基类', 'en-US': 'Base Measurement' } },
    { id: 'Event', parent: 'Entity', labels: { 'zh-CN': '事件基类', 'en-US': 'Base Event' } },
  ],
  relations: [
    { id: 'target_ref', source_class: 'Measurement', target_class: 'Entity' },
    { id: 'subject_ref', source_class: 'Event', target_class: 'Entity' },
  ],
}

const initialLayout: LayoutSnapshot = {
  nodes: {
    Entity: { x: 240, y: 60 },
    Measurement: { x: 80, y: 220 },
    Event: { x: 400, y: 220 },
  },
  collapsed: [],
  revision: 0,
}
</script>

<template>
  <main>
    <h1>KGovern</h1>
    <p>{{ messages['app.name'] }}</p>
    <OntologyCanvas :schema="initialSchema" :shared-layout="initialLayout" locale="zh-CN" />
  </main>
</template>

<style scoped>
main { max-width: 72rem; margin: 2rem auto; padding: 0 1rem; font-family: system-ui, sans-serif; }
</style>
