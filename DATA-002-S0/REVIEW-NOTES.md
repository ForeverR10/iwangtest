# Review notes -- DATA-002-S0

## What changed in the plan, and why

DATA-001 ended PARTIAL GO with three known gaps: merged bracket for counter/synergy,
no position dimension, and no current-patch rows. The obvious next step looked like
"write the per-match aggregator". S0 exists to check that premise before any of it is
built, and it does not fully survive contact with the data.

## What the probes actually establish

1. **Population is not the problem.** 98,878 Immortal matches in the settled week,
   measured from aggregates, not extrapolated from the sample.
2. **Retrieval is cheap.** 100 matches per request, near-zero dedupe loss, skip pages
   deeper. 18 requests returned 1,442 unique matches.
3. **Privacy is a real tax.** Only 27 of 40 leaderboard seeds expose a
   history at all. The other 13 answer with an empty list, indistinguishable
   from "no recent games".
4. **Batch-by-id is closed.** `matches(ids: [...])` is denied on the free token, so
   every match must be reached through one of its ten players.
5. **The fields can be trusted, with one derived rule.** Version, rank, bracket,
   position and lane are all present and agree with OpenDota where checked. But `lane`
   is faction-relative: the physical lane has to be derived, and the derivation is the
   single most dangerous line of code an aggregator will contain.

## What it does not establish

- **That a position-specific counter table is achievable on a useful timeline.**
  It is not, for most pairs. At full population coverage only 26.1% of facing pairs
  reach n=30 within twelve weeks; the median pair needs 41.3 weeks. This is the
  finding that should drive the next decision, and it is the opposite of the assumption
  behind "build the aggregator next".
- **Anything about licensing.** The terms page is 403 from here. Do not treat usage as
  permitted just because the endpoint answers.
- **The lane rule at scale.** Three matches, ten players each.

## Where a reviewer should push

- The pair model. It assumes independent hero picks. If you believe the bias is larger
  than "overestimates anti-correlated pairs", the 12-week figure moves and the verdict
  moves with it.
- The seed bias. Top-10 leaderboard players are not a random draw; the readable share
  and the pick distribution both skew.
- Whether `n>=30` is even the right gate. The report only answers "how long until a
  count reaches 30"; it says nothing about whether 30 is enough for a stable rate.

## Suggested decision, for the owner

Do not start the aggregator on the strength of this. Either narrow the product to
popular hero pairs with an explicit minimum-sample and shrinkage rule, or change the
scope (widen the bracket, accept longer accumulation) as a product decision rather
than an engineering one. The DATA-001 aggregate capability is unaffected either way.
