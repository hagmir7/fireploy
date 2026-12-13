# Backend gaps

| Area | Current Django behavior | Frontend behavior |
| --- | --- | --- |
| Deployment execution | `POST /api/deployments/` freezes the template configuration and directly starts a process for an approved Git or ZIP project source. Staff can save revision approvals through the project API. `DEPLOY_TRUSTED_SOURCES` remains an environment fallback. Untrusted tenant execution and per-tenant runtime isolation remain unfinished. | Staff can review and approve an exact revision in the Deployments tab. The frontend polls running deployments for incremental output. |
| Member domains and DNS | Django's `/api/domains/` still serves existing staff cPanel aliases. The draft owner-scoped domain viewset depends on services and serializers that are absent. | Member domain, verification, settings and DNS screens run in the demo and can target a compatible API with `NEXT_PUBLIC_OWNED_DOMAINS=1`. |
| Domain settings and docroot changes | The owner's project attachment, domain settings application, TXT verification and per-domain DNS CRUD are not wired to the current provider backend. | The frontend submits the documented payloads. The demo models attachment, validation, settings and record conflicts without making live hosting changes. |
| Project source and local workspace | Django validates ZIP uploads and clones public GitHub repositories into private storage or configured, HTTP-blocked project workspaces. The source sync action can fast-forward a Git checkout. No deploy step extracts ZIPs or publishes either source through the API. | The wizard supports ZIP uploads and public GitHub sources. The project Overview shows the synced commit and offers clone or pull. A request already accepted by Django can still complete on the server. |
| Default project domains | When `PLATFORM_DOMAIN` is configured, Django reserves the selected subdomain and maps it to the template's existing public directory inside the project. DNS and TLS readiness are outside this check. | The creation wizard previews the address. The project Overview shows its document root and offers a retry for incomplete setup or template root changes. |
| Project MySQL | Django supports owner-scoped managed cPanel MySQL and saved external connections. Deployments use the selected credentials. External connectivity is exercised during deployment. | My databases, the project wizard and project Settings offer the connection choices. The demo simulates provisioning. |

## Assumptions

- The app keeps the existing JavaScript and shadcn dashboard. Zod validates responses from the workspace contract in development and logs schema drift without exposing response values.
- The default API uses the same-origin proxy. A custom API origin must support credentialed requests with the application's session and CSRF configuration.
- The demo represents one signed-in member or one staff account per page session and makes no live provider writes.
- Project and domain deletion messages refer to server directories and deployed files. The UI does not ask the backend to delete those files.
- Project creation and deployment are distinct operations. Choosing **Deploy now** starts the approved deployment directly.
