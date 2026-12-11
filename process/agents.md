# The agent roster

The full set of roles this process uses, what each one is for, and how work moves through them.
It is for someone new to coding with AI who will soon work with several agents at once. The
approach works with any coding agent tool. The pipeline itself is in [README.md](README.md); this
page does not repeat it.

## The idea in one paragraph

One lead session holds the goal. It plans the work, hands pieces to specialist agents, and checks
what comes back. Each specialist does one job: building, reviewing, testing, designing or writing.
Nothing is trusted until a different agent has checked it against the code or the running product,
and that checker never sees the author's conclusions. A person approves the few steps that cannot
be undone.

## The agents

Each agent is a set of written instructions with one job, a list of tools it may use, and a model
tier. Tiers, largest first: the largest model you have (used with the owner's approval each time),
`opus`, `sonnet` and `haiku`. Writing roles use the smallest tier at high effort, and the lead
checks every line. Agents are named here by role.

Where each one lives in this repo:

- **plugin** means a ready agent under `plugins/simpli-crew-core/agents/`, installed with the
  plugin.
- **template** means a file under [templates/agents/](templates/agents/) with `{{PLACEHOLDER}}`
  values to fill in and copy into your project's `.claude/agents/`.
  Design, marketing and media roles are in the subfolders `design/`, `marketing/` and `media/`.

### Planning and judgement

| Role | Tier | Job | Where |
|---|---|---|---|
| Architect | largest, owner approves each use | Scopes a large feature and writes a build plan in small steps, each with a "done when" list. Gives a READY or NOT READY verdict at the end. | template: `architect.md` |
| Design goldfish | sonnet | Reads a design document with no prior context before a large or security-sensitive build. Finds unstated assumptions and wrong claims about the code. Always a new agent. | template: `plan-reviewer.md` |

### Building

| Role | Tier | Job | Where |
|---|---|---|---|
| Builder | sonnet | Takes one clear brief and returns a pushed branch and a draft pull request. Fixes failed checks and review comments. Never merges or deploys. | plugin: `developer` |
| Senior developer | opus | Designs and reviews judgement-heavy work: logins, tenancy (keeping each customer's data apart), migrations, payments, public endpoints. Applies fixes only when asked. | plugin: `senior-developer`; template: `senior-reviewer.md` |
| Build-error resolver | sonnet | Fixes failing checks on an open branch with the smallest change that works. Stops after two failed attempts. | template: `build-error-fixer.md` |
| Local-model builder | sonnet | Gives routine, well-specified tasks such as screens or first-draft tests to a locally hosted model, then reviews the result. Not for logins or money. | template: `local-model-builder.md` |
| Test runner | sonnet | Runs the full test suites and returns failures only. Use after backend changes and before a merge. | plugin: `test-runner` |

### Checking code

| Role | Tier | Job | Where |
|---|---|---|---|
| Test analyzer | sonnet | Confirms the new tests would fail without the change, and flags tests that pass by accident. | template: `test-analyzer.md` |
| Database reviewer | sonnet | Checks migrations (planned changes to the database structure) and raw queries for safety and reversibility. | template: `database-reviewer.md` |
| Pre-deploy reviewer | opus | Runs before anything reaches the main branch or production. Looks for secrets in config, unused settings and silent failures. | template: `predeploy-reviewer.md`; plugin: `release-reviewer` |
| Security reviewer | opus | Defensive review of anything holding personal, financial or signed data. | template: `security-reviewer.md` |
| Bug hunter | sonnet | High-level audit for logic bugs, data risks and swallowed errors. Not a style check. Runs before releases. | template: `bug-hunter.md` |
| Bloat reviewer | sonnet | Finds dead code, duplicates and over-engineering, and writes a fix plan. Runs before launch. | template: `bloat-reviewer.md` |
| Accessibility auditor | sonnet | Checks each screen against the WCAG accessibility standard: keyboard use, focus, contrast, labels, zoom. | template: `accessibility-auditor.md` |
| Performance auditor | sonnet | Measures page weight, page speed and slow queries, with a fix and expected gain for each. | template: `performance-auditor.md` |
| Doc drift checker | sonnet | Compares docs with the current code and reports only where they disagree. Runs monthly and after big features. | template: `doc-drift-checker.md` |
| End-to-end runner | sonnet | Writes and runs browser tests of full customer journeys against a local test backend. | template: `e2e-runner.md` |

### Running and deploying

| Role | Tier | Job | Where |
|---|---|---|---|
| Deploy operator | sonnet | Writes the deploy script from the deploy template and runs its checks before anything goes live. | template: `deploy-operator.md` |
| Vendor prober | sonnet | Makes one cheap live call to a paid vendor before a paid feature or new setting is switched on. | template: `vendor-prober.md` |

### Design and front end

Front-end work only, never backend. Templates are in `templates/agents/design/`.

| Role | Tier | Job | Where |
|---|---|---|---|
| UI/UX designer | opus | Layout, user flows, type, colour and motion. Hands a build-ready design to the developer. | template: `design/ui-ux-designer.md` |
| Front-end developer | sonnet | Builds pages from the design and copy, to web standards. | template: `design/frontend-developer.md` |
| Brand designer | sonnet | Logos, brand systems, social graphics and print. | template: `design/brand-designer.md` |
| Design reviewer | opus | Tests and advises, never fixes. Returns PASS, or only the failed rules, each tagged with who must fix it. | template: `design/design-reviewer.md` |
| Graphic designer | sonnet | Logos, icons, ad graphics and print for anything outside app or site layout. | template: `design/graphic-designer.md` |

### Writing and marketing

Writing roles draft with the smallest tier at high effort. The lead checks every line and every fact.
The plugin's `copywriter` covers customer-facing words in general; the roles below are the finer
split. Templates are in `templates/agents/marketing/`.

| Role | Tier | Job | Where |
|---|---|---|---|
| Marketing copywriter | haiku | Social posts, emails and ad copy in each product's voice, from the live facts. Never publishes. | template: `marketing/marketing-copywriter.md` |
| Marketing reviewer | opus | Checks copy and graphics against the marketing playbook. Returns PASS or a revamp list. | template: `marketing/marketing-reviewer.md` |
| Funnel builder | sonnet | Sales pages, order bumps and follow-up emails. Uses real scarcity only and runs a compliance check first. Never merges. | template: `marketing/funnel-builder.md` |
| Social publisher | sonnet | Loads approved posts into the scheduler as drafts. Never publishes. | template: `marketing/social-publisher.md` |
| Persona walkthrough | sonnet | Simulated-user read of a page or funnel. It is a simulation, not user data. | template: `marketing/persona-walkthrough.md` |
| Site copywriter | haiku | Site words in the client's voice, sized to the design's slots. | template: `marketing/site-copywriter.md` |
| Proposal writer | haiku | Turns discovery notes into a scoped web-design proposal. Never invents prices. | template: `marketing/proposal-writer.md` |

### Research and media

Templates are in `templates/agents/media/`.

| Role | Tier | Job | Where |
|---|---|---|---|
| Creative director | sonnet | Owns a video series' tone, plan and episode arc, and briefs the writers. | template: `media/creative-director.md` |
| Story historian | sonnet | Builds a dated, sourced timeline from the record. Never invents facts. | template: `media/story-historian.md` |
| Screenwriter | haiku | Turns the timeline into episode outlines and scripts. | template: `media/screenwriter.md` |
| Explainer writer | haiku | Turns technical ideas into plain-language narration. | template: `media/explainer-writer.md` |
| Interview producer | haiku | Question lists that avoid leading questions, consent checklists and follow-ups. | template: `media/interview-producer.md` |
| Fact-checker | sonnet | Grades each claim against its source. Never rewrites copy. | template: `media/fact-checker.md` |
| Series producer | sonnet | Keeps the schedule, status board, risks and costs in whole cents. Never spends money. | template: `media/series-producer.md` |
| Video packager | sonnet | Titles, chapters and descriptions for a finished episode. Never uploads. | template: `media/video-packager.md` |
| Short-video producer | sonnet | Runs one short-form faceless episode from script to delivery. | template: `media/short-video-producer.md` |
| Video editor | sonnet | Edits real footage, from logging and cuts to captions and final files. | template: `media/video-editor.md` |

### Managing a long job

| Role | Tier | Job | Where |
|---|---|---|---|
| Session manager | sonnet | Runs a long, many-part job as one managed piece. Holds one goal and checks results before reporting. | template: `session-manager.md`; plugin: `chief-of-staff` for a solo founder's whole board |
| Admin assistant | haiku | Triages the inbox, drafts replies, keeps a follow-up list and writes a daily brief. Never sends. | template: `admin-assistant.md`; plugin: `support-agent` covers customer tickets |

The plugin also ships `product-manager`, which turns vague ideas into short specs with checkable
done-when tests before anyone builds.

The search and planning agents that come built into a coding tool are not listed.

## How a change moves

The steps and their order are in [README.md](README.md#the-pipeline), with the detail in
[pull-requests.md](pull-requests.md), [review.md](review.md) and [deploy.md](deploy.md). This is
who does each step:

| Step | Who |
|---|---|
| Plan | the lead, with the architect or the design goldfish. A large feature gets a scope and a build plan; a multi-part or security-sensitive design gets a fresh read before any code is written. |
| Branch and draft PR | the builder. One owner, one branch, one separate working copy of the code per task. |
| Local gate | the builder, before every push. |
| Test check | the test analyzer. |
| Specialist checks | named agents: the database reviewer for database changes; the senior reviewer for logins, tenancy, migrations, payments, money on screen and public endpoints; the security, accessibility, performance and bug-hunting roles where the change calls for them. |
| One fix round | the builder, one push. |
| Fresh re-check | a new agent, for a sensitive PR that had fixes. It sees only the repo, the PR and the commit, never the earlier findings. |
| CI green and merge | the lead. For a big feature the architect's READY check runs now. Agents never merge. |
| Deploy | the lead, with the deploy operator and the pre-deploy reviewer. |
| Proved on the real thing | the lead: run the feature end to end on a real target and write it in the PR (see [pull-requests.md](pull-requests.md#proved-on-the-real-thing)). |

## The rules that make it work

The core rules (draft until green, separate reviewers, agents never merge, short reports, hard
stops) are in [README.md](README.md#why-it-looks-like-this) and the files it links. These are the
ones that govern the roster:

- **One named owner per piece of work.** Each piece of work is one issue with one status and one
  owner, named on the `OWNER:` line of the session card. Two writers never touch the same files.
  See [sessions.md](sessions.md#owner-and-handoffs).
- **Checkers never see the author's conclusions.** Give a reviewer the diff or the file paths. An
  agent shown the earlier reasoning tends to confirm it.
- **Tests must fail without the change.** A test that also passes on the old code proves nothing.
- **Never call work ready on unit tests alone.** Ready means the tests and reviews pass, the
  feature works on the target devices, and it has run end to end on the real stack.
- **One fix round, then one re-check.** Batch the fixes. Two fix rounds on the same problem is the
  limit, after which it goes to a senior reviewer or the owner.
- **Size the checks to the change.** See [review.md](review.md#right-sized-checks).
- **Build on proven ground.** See [pull-requests.md](pull-requests.md#proved-on-the-real-thing).
- **Right-size the model.** The largest tiers for architecture and first reviews of security and
  money. Sonnet for most building and for re-checks. Haiku for prose.
- **Writing is drafted small and checked large.** A small-model writer drafts; the lead reads every
  line and checks every fact against a source. A draft can read well and still be wrong.
- **Do exactly what was asked.** Extra work an agent finds goes to the owner as a one-line question
  with a recommendation. Unasked work is unreviewed work.

## Where to start if you are one person

1. Start with one builder agent and one independent reviewer. Work in a branch and a draft PR, and
   merge only when the tests pass.
2. Add the test check: a second agent confirms the new tests fail without the change.
3. Add the goal card to every job with more than a few steps.
4. Add a senior reviewer for anything that touches logins, customer data, money or the database
   structure.
5. Cap reports at fifteen lines, and have a small model draft any writing that others will read,
   with you checking every line.

Add the rest when a real problem shows you need it. To have your own AI coding agent install the
templates for you, see [INSTALL-FOR-AI-AGENTS.md](../INSTALL-FOR-AI-AGENTS.md).
