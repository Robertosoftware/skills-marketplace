# skills-marketplace

A Claude Code plugin marketplace with one plugin per internal library. Each plugin holds
one skill, `skills/<library>/SKILL.md`, that describes the library's public API, usage
patterns, and gotchas. Nobody edits these skills by hand. A library's release regenerates
its skill and opens a PR here.

```
library release ──► generate-skill.yml (claude -p reads the library, writes SKILL.md)
                    ──► PR "lib-a skill update to 1.1.0" on skill/lib-a/1.1.0
                    ──► validate.yml + code-owner review ──► merge to main
                    ──► machines with the managed policy auto-update in the background
```

## Layout

| Path | What it is |
| --- | --- |
| `.claude-plugin/marketplace.json` | The catalog: one entry per plugin, relative-path source |
| `plugins/<lib>/.claude-plugin/plugin.json` | `name`, `description`, and a pinned `version` (the library's release version) |
| `plugins/<lib>/skills/<lib>/SKILL.md` | The generated skill |
| `.github/workflows/validate.yml` | Required PR check (see below) |
| `.github/workflows/generate-skill.yml` | Reusable workflow that library repos call on release |
| `.github/scripts/check_pr.py` | PR policy used by `validate.yml` |
| `.github/CODEOWNERS` | Admins own the catalog and workflows; each library's owners own its plugin folder |
| `consumer/` | Managed policy for machines that should get these plugins |

## What `validate` enforces

A PR fails if any of these hold:

1. `claude plugin validate --strict` fails for the marketplace or for a plugin the PR changes.
   `--strict` turns warnings into failures, such as missing `author` or SKILL.md frontmatter.
2. The PR touches more than one `plugins/<name>/` folder. The one exception: the author
   has admin permission on this repo, every touched folder is new, and the PR adds
   each one to `marketplace.json`.
3. A plugin that already exists on `main` changes without a change to its `version`.
   Installed copies update only when the version string changes, so a change without a
   bump would never reach users.

## Onboard a new library

Done by an admin, once per library. The PR template below adds only one folder, so it
passes rule 2 without the admin exception.

1. **Add the plugin here** in one PR:
   - `plugins/<lib>/.claude-plugin/plugin.json` with `"version": "0.0.0"`, a `description`, and an `author`
   - `plugins/<lib>/skills/<lib>/SKILL.md` placeholder with `name: <lib>` and a `description` in the frontmatter
   - a `{ "name": "<lib>", "source": "./plugins/<lib>" }` entry in `marketplace.json`
   - a `/plugins/<lib>/ @<owners>` line in `.github/CODEOWNERS`

   Run `claude plugin validate --strict .` locally before you push. The plugin name must
   match the library repo's `library:` input exactly, using lowercase letters, digits, and `-`.
2. **In the library repo**, add `.github/workflows/release.yml`:
   ```yaml
   on:
     release:
       types: [published]
   jobs:
     skill:
       uses: Robertosoftware/skills-marketplace/.github/workflows/generate-skill.yml@main
       with:
         library: <lib>
       secrets:
         ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
         MARKETPLACE_TOKEN: ${{ secrets.MARKETPLACE_TOKEN }}
   ```
   Then set the two secrets on the library repo:
   - `ANTHROPIC_API_KEY`
   - `MARKETPLACE_TOKEN`: a fine-grained PAT or GitHub App token with **Contents** and
     **Pull requests** write on this repo. Use a bot identity, not a code owner. GitHub
     doesn't let a PR's author approve the PR, so if the token belonged to a code owner
     that owner could never approve the bot's PRs.
3. **Turn it on for consumers**: add `"<lib>@skills-marketplace": true` to `enabledPlugins`
   in `consumer/managed-settings.json` and redeploy that file.
4. **Release the library** with a semver tag, like `v1.0.0` or `1.0.0`. The workflow strips a
   leading `v`, so tag `v1.0.0` becomes plugin version `1.0.0`.

### Release tags

Each release needs a new version. Re-publishing the same tag force-updates the bot's
`skill/<lib>/<version>` branch and the open PR. If the PR for that version is already
merged, rule 3 fails the new PR, because the version matches `main`.

## How generation is sandboxed

`generate-skill.yml` runs `claude -p` in the library checkout with
`--permission-mode dontAsk`. That mode denies every tool call that isn't pre-allowed.
The allow list is `Read`, `Glob`, `Grep`, and `Edit(./.skill-out/**)`, and Claude Code
applies the `Edit(...)` path rule to `Write` too. Bash and web tools are also
disallowed outright. The workflow seeds `.skill-out/` with the current SKILL.md, so the
new skill starts from the old one. The workflow then copies only
`.skill-out/skills/<lib>/SKILL.md` into `plugins/<lib>/` and ignores any other files.

## Consumers

`consumer/managed-settings.json` registers this marketplace with `autoUpdate: true` and
force-enables the plugins. Install it with `sudo consumer/install-managed-settings.sh`,
which writes `/etc/claude-code/managed-settings.json`. Each user also needs a git
credential that doesn't prompt, because this repo is private. `gh auth login && gh auth setup-git`
sets one up. The policy also sets `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`, so clones skip the
SSH probe and use that credential.

If the org also delivers **server-managed settings** (claude.ai admin console), those
win and the plugin keys in this file are ignored unless `managedSourcesBehavior` is `"merge"`.
