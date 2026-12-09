# Built-in OAuth 2.1 authorization server with pluggable IdentityProvider interface

KGovern ships an internal OAuth 2.1 authorization server (Authorization Code + PKCE) backed by a local account store so offline deployments and generic MCP hosts (Codex, Claude Code, pi, dsh) work out of the box with tokens binding both user (`sub`) and agent client (`client_id`). User authentication is isolated behind an `IdentityProvider` interface so enterprise SSO (OIDC, LDAP/AD) can be plugged in later without changing MCP gateway, RBAC, or audit code.

**Considered Options**
- **Mandatory external IdP (Keycloak / AD / LDAP)**: rejected for initial delivery because pilot environments are offline and may not yet have a unified enterprise IdP ready, which would block development and M2–M4 verification.
