# Layered extension loading: runtime YAML declarations, deploy-time code plugins

To satisfy zero-core-change extensibility (`1.3`, `2.8`, `3.2b`) without introducing remote code execution inside an offline governance platform, declarative business module packages (classes, properties, SHACL shapes, SKOS vocabularies, extraction prompts, UI forms) load and version dynamically at runtime via Web/MCP, whereas executable extensions (custom file parsers such as MinerU/LibreOffice adapters and custom validators) register only at deploy time via Python plugin entry points or sidecar services.

**Considered Options**
- **Web-uploaded sandboxed Python scripts**: rejected because maintaining an airtight Python sandbox inside the governance core adds high security risk and operational complexity with little gain over deploy-time plugin registration.
