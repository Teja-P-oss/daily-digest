# Parallel digest research

This workflow applies to the coordinating Codex agent when generating an edition. A delegated
researcher follows only its assigned section and does not spawn more agents. `DIGEST_BRIEF.md`
remains the editorial and JSON contract. The OpenAI API generator is a separate, single-request path.

## Prepare once

1. Read the brief, resolve the target and actual generation dates in Asia/Kolkata, and check for an
   existing edition before researching. Replacement still requires explicit user authorization.
2. Create a unique temporary directory outside `data/` for this edition. Keep its path for recovery.
3. Inspect the archive once. Give workers the relevant excluded titles and canonical links, recent
   topic fields, and adjacent advance-edition choices. Pass a compact list rather than entire issues.
4. Record the start time. Log when each section starts and finishes and when validation and the
   GitHub push finish. Report elapsed time without claiming a speedup from unmatched runs.

## Research concurrently

Spawn these three workers before doing the news research. Give each the same target date, actual
generation date, edition kind, applicable archive exclusions, and its exact absolute output path.
Workers inherit the selected model and reasoning settings; do not change models to obtain speed.

| Owner | Output file | Exact top-level keys |
| --- | --- | --- |
| Inside-domain researcher | `inside.json` | `domain1`, `domain2` |
| Outside-learning researcher | `outside.json` | `outside1`, `outside2` |
| Markets researcher | `markets.json` | `stocks`, `earnings` |
| Coordinator, during worker research | `news.json` | `india`, `world` |
| Coordinator, after reading all sections | `editorial.json` | `edition`, `takeaways` |

The inside researcher owns the hardware-optimized ML imaging anchor and the different-track paper.
The outside researcher owns both accessible picks so their fields differ. The markets researcher
owns both countries' watchlists and confirmed upcoming US earnings, using the advance rules when
applicable. The coordinator owns both news feeds to prevent cross-region duplicate stories.

Each worker must:

- Read the brief and the `Paper`/`News`/`Stock`/`Earning` field limits in `update_website.py` once.
  Write complete final objects, not outline notes or placeholders. Use clean JSON without Markdown.
- Research with live sources. Verify direct URLs and factual claims. For current editions, put
  quote/session timestamps in stock reasons; never silently mix intraday values with closes.
- Write only its assigned fragment in the temporary directory. It may keep a separate short
  evidence note there with source URLs, cutoffs, and unresolved questions. Never edit `data/`,
  application files, or another worker's fragment; never commit, push, or run either shell launcher.
- Report its path, completion time, and any uncertainty to the coordinator. Keep intermediate
  outputs compact; do not paste long source pages into the shared conversation.
- Use direct `if` checks in shell preflights or task-specific variable names. In zsh, `status` is
  read-only; assigning to it fails even if the underlying check succeeded. Switch sources after an
  explicit robots/non-retryable response instead of repeatedly opening the blocked URL.

## Merge and publish once

1. Collect all three worker results while completing news. Retry a failed worker or finish its
   section directly; never publish an incomplete edition. Use serial work if agent tools fail.
2. Read the fragments and evidence notes. Check archive repeats, imaging hardware evidence,
   different inside tracks, accessible outside picks, conflicting dates, and unverified claims.
   These editorial checks are not all covered by the JSON validator. Recheck disputed evidence;
   avoid repeating already completed research without a concrete concern.
3. Write `editorial.json` with the edition notice and cross-section takeaways. Preserve correct
   worker prose instead of rewriting all sections. Make only necessary corrections in the scratch
   files before assembly.
4. Assemble and validate deterministically, without another model generation:

   ```bash
   python3 assemble_digest.py --date YYYY-MM-DD --work-dir /absolute/temporary/directory
   ```

   The result is `digest.json` in that directory. Missing fragments, unexpected keys, schema errors,
   cross-section conflicts, or invalid advance data fail before an archive file is touched.
5. Only the coordinator calls the publisher:

   ```bash
   bash publish.sh --date YYYY-MM-DD --input /absolute/temporary/directory/digest.json
   ```

   Add `--advance` for a future date and `--force` only with explicit replacement authorization.
   Confirm the push succeeds. Preserve scratch files and report genuine failures, even if a later
   retry succeeds. Distinguish expected negative-test errors and blocked source fetches from defects.
   In a workspace sandbox, Git metadata writes may require approval review. If that restriction is
   known from a prior attempt, use the available approval mechanism for the publisher; do not first
   repeat a known-blocked command, hide Git errors, or bypass permissions globally. Retrying a
   permission failure does not authorize replacing an edition or changing its date.
6. For vacation batches, finish publishing one date before beginning the next date's research.

## Serial fallback

`bash run.sh --serial` disables subagent tools for that invocation and requests direct research.
The coordinator can still use the same fragment format and assembler. In a desktop chat, an explicit
request for serial research has the same effect. Serial fallback must retain every editorial check.
