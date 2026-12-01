# Record when a personal access token was first used

- **Owner:** Dmytro
- **Slice:** Roadmap 102.5745, its part in this repo.
- **Design:** no UI change. One line in Work's Done shows a truer time.
- **MCP:** none needed. No tool reads or sets it.

## Goal

Connexity knows when an assistant that uses a token connected.

A token counts as connected from its first use, but only its creation and last use are
stored. So "Assistant connected" in Work's Done shows when the setup prompt was copied,
which can be long before anyone pasted it, and a token used for the first time cannot be
told from one used before. A connection made with a sign-in already has its time.

## Changes

- `personal_access_token.first_used_at`, empty until the token is used. The first call made
  with it sets it, and nothing changes it after.
- It is set once even when two first calls arrive together.
- An assistant's connection time (`assistants_by_token`, which Work's Done and Readiness
  read) is the first use, in place of the creation.
- **Migration 0063:** tokens that were used before get their creation time, which is what
  was shown for them; the first use is not known. Tokens never used stay empty.
- Nothing on the web or in the API answers the new column.

## Decisions

- **The first use is stored.** Decided, Dmytro 2026-12-01 (chose "Store the first use").

Proposed:

- Tokens used before the change take their creation time.

## Done when

- A new token has no first use; the first call sets it; later calls leave it.
- A token refused (revoked, unknown) sets nothing.
- "Assistant connected" in Work's Done has the first use's time, for a token made earlier.
- The order of a workspace's assistants follows it.
- After the migration a used token has its creation time and an unused one none.
- The token list in Account answers what it did before.

## Out of scope

- Showing the first or last use anywhere.

## Risks

- **A write on the first call.** The last use is already written on a token's calls, at most
  once a minute; this adds no second write.

## Outcome

### Deviations from the plan

- **A token first used while the change deploys** may be used by the version before, which
  records only the last use. Its next call takes that last use as the first.

### Check results

| What | How | Result |
|---|---|---|
| No first use until a call; the first sets it; later calls move the last use only; the API answers what it did | `test_personal_access_tokens.py` | Pass |
| Two first calls at once keep one first use | the same | Pass |
| A refused (revoked) token records nothing | the same | Pass |
| "Assistant connected" in Work's Done, and the order of assistants, follow the first use | the same | Pass |
| A token used during the deploy | the same | Pass |
| The migration: a used token takes its creation time, an unused one none | the same | Pass |
| Readiness and Work, unchanged otherwise | `test_readiness.py`, `test_work_page.py` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

No play-through server: the route tests send the same requests through the API.

### Review (`/code-review`)

One finding, true before this change and left alone: a deactivated person's call is refused,
but is recorded as a use of their token.

### Not done

None.
