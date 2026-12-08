# g2p_KMS

Knowledge management for OpenG2P. This repository contains the Knowledge Library and staff editor, contextual Help, the guide corpus and mapping assets, and the illustrated documentation builder. The starting corpus contains **568 sandbox reference guides**, including **295 contextual guides** at the field, screen and workflow levels. New runtime installations load the corpus as drafts by default. Each operational version goes through human authoring, independent review and separate publication.

- [Illustrated implementation guide](docs/OORU-KMS-Implementation-Guide.pdf)
- [OORU staging and handover checklist](docs/UAT-and-handover.md)
- [Upstream OpenG2P deployment documentation](https://github.com/OpenG2P/openg2p-documentation/blob/latest/deployment/README.md)

## Repository map

| Folder | What it does |
| --- | --- |
| `kms/` | Python Knowledge Library and SQLite schema, editorial decisions, version history, role checks, the source seed, translation inventory and sandbox reference metadata. |
| `kms/knowledge/` | Browser Help scripts and styling, the contextual topic catalogue and screen-to-guide mappings. Resolve from application, role, route, screen state, focused field and related workflow. |
| `kms/registration-ui/` | Jinja views for the library, articles, staff editor, version history, review register and version evidence. The receiving gateway provides `base.html` and authentication. |
| `kms/release/` | Destination host configuration, a release staging tool that generates assets, tags and proxy instructions, and the existing-library seed merge utility. |
| `kms/platform-docs/` | Builds and checks the illustrated reference site and its search index, sitemap and topic pages. JSON files define chapters, diagrams and screenshot placements. |
| `kms/platform-docs/branding/` | Wordmark and symbol for the reference documentation site. |
| `kms/platform-docs/visuals/` | Guide screenshots and diagrams’ supporting illustrations, including mobile variants. |
| `docs/` | Illustrated OORU implementation guide and staging and handover checklist. |
| `docs/assets/` | Images used in the illustrated handover. |
| `tests/` | Isolated Flask/SQLite editorial-flow tests and browser resolver contract tests with local fixtures. |

## Preview the reference documentation

Install Git and Python 3.10 or later. The snippets use Bash. Authenticate GitHub with an account that has read access to the private repository.

```bash
git clone https://github.com/ssathvick/g2p_KMS.git
cd g2p_KMS
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt

PREVIEW=$(mktemp -d)
python kms/platform-docs/build.py "$PREVIEW" --prefix= --origin http://127.0.0.1:8000
python -m http.server 8000 --bind 127.0.0.1 --directory "$PREVIEW"
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). The reference build checks 29 chapters, 295 contextual topics, 273 other library topics and 598 pages including the home page. This preview demonstrates the documentation. The staff workflow uses an authenticated gateway.

## Stage a destination release

Use an isolated branch or staging environment and record the OORU application revisions. The KMS runtime targets a compatible Python/Flask registration gateway. The supplied browser Help integrations target the NSIPA OpenG2P screen contracts. On stock OpenG2P, wire Help into your actual UI layout and adapt the session/CSRF/role and screen contracts below. The KMS package can be staged independently of OpenG2P service installation.

From the checkout, with the virtual environment active:

```bash
CONFIG="$HOME/g2p-kms.local.json"
cp kms/release/docs-help.example.json "$CONFIG"
# Edit CONFIG before staging.
RELEASE="/srv/nsipa-knowledge/releases/$(git rev-parse --short=12 HEAD)"
python kms/release/prepare_docs_help.py --config "$CONFIG" --output "$RELEASE"
DOCS_HOST=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["docs"])' "$CONFIG")
PLATFORM_HOST=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["platform"])' "$CONFIG")
```

Use distinct HTTPS service hostnames in the supplied map. Keep the config outside Git. Set `registration_upstream` to the gateway origin reachable by the proxy. The staged `registration/` contains deployable Python, JSON and Jinja files. The staged `source/` holds the documentation generator and seed snapshot. The staged `help/` contains the four versioned browser assets referenced in `help-tags.html`. The generated proxy examples assume `/srv/nsipa-knowledge/current`. Update the path for a different release root.

## Deploy the KMS runtime

### Existing NSIPA-compatible gateway

Find the gateway source, its Python environment, service unit, SQLite database and templates directory. The registration app must install the blueprint once at startup. In an existing NSIPA gateway, keep its existing call to `knowledge_management.install(...)`.

1. Record the active release, file paths and unit name. Stop all writers in a staging maintenance window. Take a consistent SQLite backup using SQLite’s backup API and save the current KMS files and templates at their original relative paths. Keep these backups in a restricted directory outside the checkout.
2. Copy the staged `registration/*.py` and `registration/*.json` beside the gateway’s installed `knowledge_management.py`. Copy the staged `registration/templates/knowledge-*.html` into the gateway templates directory. Keep the target `base.html`, app configuration and existing session code.
3. Set the Flask config before KMS installation. `KMS_REFERENCE_SEED="draft"` (default) creates new reference guides as unpublished drafts, `"off"` initializes the schema only, and `"reference"` exposes the sample corpus for isolated sandbox review. Startup leaves existing guides in their current state. `KMS_LEGACY_REVIEWER_ACCESS` defaults to false. Map explicit KMS roles for OORU.
4. Start one gateway instance first so it can initialize or upgrade the KMS tables. Check its logs and run the read and role checks below before enabling additional instances or opening traffic.

For the default paths of the earlier sandbox release, the file-copy step is:

```bash
REG=/opt/openg2p-lab/registration
sudo install -m 0644 "$RELEASE"/registration/*.py "$RELEASE"/registration/*.json "$REG/"
sudo install -m 0644 "$RELEASE"/registration/templates/knowledge-*.html "$REG/templates/"
```

Build against curated content on an existing site by editing the current versions through the staff workspace. The merge utility is for an explicitly authorized **reference seed refresh in a sandbox**. It previews changes by slug before an optional apply and preserves locally edited, archived, restricted and in-progress items. It publishes introduced or updated reference entries, so use the editorial interface for operational publication.

```bash
python kms/release/merge_knowledge.py \
  --database "$REG/intake.sqlite" --seed "$RELEASE/registration/knowledge-seed.json"
```

Run the preview with a deployment identity that can read the SQLite target. Use `--apply --backup /restricted/path/new-backup.sqlite` only during the scheduled sandbox window. Start the compatible gateway after deployment to populate new version metadata.

### Different OpenG2P application stack

Host the KMS in a Flask gateway or service under `/registration` and link it from the OpenG2P applications. The gateway adapter calls `knowledge_management.install(adapter)` once and supplies:

- A Flask `app`, `PREFIX='/registration'` and a template renderer `page(template, **context)` with `prefix`, `user`, `staff` and `csrf`. The local layout provides a Jinja `content` block.
- A transactional SQLite context manager `db()` with `sqlite3.Row` rows, read helpers `rows()` and `one()` returning dictionaries, and `stamp()` for UTC history timestamps.
- An authenticated request context with a stable `g.user['sub']` and server-validated role claims, `g.session['mode']='staff'` for staff, `g.staff` for the optional legacy scope, and `require_user()` returning HTTP 401 for anonymous requests. Configure a trusted staff login route at `/registration/login`. Initialize empty identities for anonymous users. Use the gateway’s existing session integration.
- Request-wide CSRF enforcement for all KMS POST routes using the hidden `csrf` field, secure session cookies, and a private SQLite persistent volume with a backup schedule. The browser role used to choose a Help article is independent of the server-side permissions.

| Function | Gateway role claim |
| --- | --- |
| Author and submit | `iqs-registration-officer` |
| Independent review or return | `iqs-verification-officer` |
| Publish, archive and restore | `iqs-programme-supervisor` |

Reviewers and publishers can also edit. The runtime prevents the author from reviewing the same version and prevents either the author or the reviewer from publishing it. Map OORU’s actual roles to these claims at the trusted identity boundary.

## Add contextual Help to an application

1. Point `current` at the verified release. Include the generated `nginx-help.conf` in each integrated application’s virtual host, or implement the equivalent same-origin asset alias and anonymous read-only feed in OORU’s ingress. Strip auth headers and cookies on the feed request. If the gateway uses additional identity headers, strip those as well. Verify the response omits `Set-Cookie` and any staff content. Use upstream TLS verification if the proxy connects over HTTPS.
2. Include the versioned tags from `$RELEASE/help-tags.html` once in each application layout. Keep the order. Confirm the hostname resolves to the intended service. For shared hostnames or a different route structure, adapt service detection and selectors in `kms/knowledge/contextual-help.js` and the resolver map for that stack, then rebuild. Add a **Knowledge Library** menu link to `https://<platform>/registration/knowledge`.
3. Map one real screen in staging. Use its service, route, authenticated role, state and field label. Use `data-km-screen`, `data-km-stage`, `data-km-module`, `data-km-status` and related supported attributes where needed. Check the [resolver fixtures](tests/test-contextual-rebuild.cjs), [topic catalogue](kms/knowledge/contextual-catalog.json), and [screen mapping](kms/knowledge/screen-guide-mappings.json) before modifying an existing mapping. Retest desktop, mobile, keyboard and the fallback guide.
4. Open the target screen and select **Help**. Compare the title and guidance level with the expected mapping. Use an anonymous request to confirm that the same-origin feed includes public guidance only.

## Use the staff workflow

Open **Knowledge management** at `/registration/knowledge/admin`. Find a seeded draft or start a new guide. Write field guidance for a specific value and its valid format, screen guidance for the steps an assigned role can take, or workflow guidance for the handoffs and exceptions across screens. Record the controlling SOP revision and section for policy claims, the target screen or dependency, audience, visibility and review date. Save and submit the precise version.

For a seeded guide, check the wording against OORU’s application revision and save the draft under your staff account before submitting it. This assigns the operational version to a named author.

A named verifier reproduces the instructions in staging and records review evidence or a return reason. A different publisher opens the reviewed version and publishes it. Check the public Help feed or the restricted signed-in library according to the article’s visibility. Use **Staff review register** to export exact-version evidence, compare independent assessments or find guides affected by a policy or UI change. Reference-seed import and technical checks do not confer business approval.

## Rebuild the illustrated site

For staging, build the full reference site from the staged source:

```bash
python "$RELEASE/source/platform-docs/build.py" "$RELEASE/site" \
  --prefix= --origin "https://$DOCS_HOST"
```

For an existing approved documentation corpus, export the **anonymous** public feed and pass it as `--knowledge-file` in a fresh output directory:

```bash
FEED=$(mktemp)
curl --fail --silent --show-error \
  "https://$PLATFORM_HOST/registration/api/knowledge?include_roles=1" -o "$FEED"
python "$RELEASE/source/platform-docs/build.py" "$RELEASE/site-reviewed" \
  --prefix= --origin "https://$DOCS_HOST" --knowledge-file "$FEED"
```

The full documentation build requires all catalogued contextual guides to be present. Keep the static reference site in staging during gradual adoption, or curate the catalogue and the static chapters, diagrams and images for the exact public release. The builder checks links, search, sitemap and guide coverage. Use a new output directory for each release to avoid stale files.

Configure the docs virtual host to serve the selected generated directory, with `index.html` as the index. For the staging example, set the root to `/srv/nsipa-knowledge/current/site`. Switch the common release pointer with an atomic rename on the same filesystem:

```bash
CURRENT=/srv/nsipa-knowledge/current
sudo ln -s "$RELEASE" "${CURRENT}.next"
sudo mv -Tf "${CURRENT}.next" "$CURRENT"
sudo nginx -t
sudo systemctl reload nginx
```

Record the previous target before switching. When the selected directory is `site-reviewed`, set the reviewed docs root accordingly.

## Verify and roll back

```bash
python -m unittest discover -s tests -v
node tests/test-contextual-rebuild.cjs
curl --fail --silent --show-error \
  "https://$PLATFORM_HOST/registration/api/knowledge?include_roles=1"
```

For acceptance, run the [OORU staging and handover checklist](docs/UAT-and-handover.md). Record the target commit, application revisions, human role assignments and guide IDs with versions. If the pilot fails, roll back the Help/layout references and docs root to the previous verified release. To roll back runtime and data, stop writers, restore the prior KMS files and the consistent database backup, reconcile edits accepted after the backup, and rerun sign-in, visibility and Help tests.

The extracted KMS baseline comes from the NSIPA KM Cycle 2 source snapshot `e0f59452666c6d0a914723f900d58a3b4e71a9b4`. The guide corpus and UI screenshots describe the sandbox revision. Verify their applicability on OORU’s installed version before using them for operations.
