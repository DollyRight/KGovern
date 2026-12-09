<script setup lang="ts">
import messages from '../../locales/zh-CN/messages.json'
</script>

<template>
  <main>
    <h1>KGovern</h1>
    <p>{{ messages['app.name'] }}</p>
  </main>
</template>

<style scoped>
main { max-width: 56rem; margin: 4rem auto; font-family: system-ui, sans-serif; }
</style>
