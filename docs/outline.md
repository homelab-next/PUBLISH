Date: 2026-12-07. An outline for the owner to review, not a design.

## 1. Purpose

PUBLISH closes the dissemination step of the intel cycle. It holds product templates as data, the analytic standards products are written to, and the consumer feedback record that closes a question and feeds lessons back. It takes no action: no network contact, no credentials, no sending. A person publishes through CASE's release gate; PUBLISH holds formats and standards only.

The six words, as jobs:

- **Products**: the catalogue of product types and who each is for.
- **Updates**: short periodic or event-driven status.
- **Briefs**: decision briefs for a named audience.
- **Longforms**: full reports (incident, hunt, assessment, lessons write-up).
- **Insights**: analytic judgements with confidence.
- **Stories**: narrative of what happened, a timeline for a general audience.
- **Highlights**: the few things a reader must not miss.

## 2. What it owns (and what it does not own)

Owned: product templates as data (sections, required fields, audience, handling marking); analytic standards (confidence levels, source reliability, estimative language, separating fact from judgement); consumer feedback records; the mapping of which library records feed which product.

Not owned: the release gate (CASE holds it); lesson records (LEARN owns them; PUBLISH only writes them up for an audience); the question register (ASQ); the agents' equipment (LOADOUT); strategy content (GOALS); the prioritised plan (PLANS); the chain engine (Strat2Task); pivot and source reach (PATH).

## 3. The objects

### 3.1 The item: a product template, pulled by ID

One item per product type. IDs are short tokens: `UPD-001`, `BRF-001`, `LGF-001`, `INS-001`, `STR-001`, `HLG-001`. Each item has sections:

| section | content |
|---|---|
| `summary` | what the product is, who it is for, when it is produced |
| `audience` | the named role or group that receives it |
| `marking` | handling marking (e.g. TLP:GREEN) |
| `sections` | ordered list of required sections with field names and types |
| `inputs` | which library records feed it (e.g. `hunt:findings`, `clear:after-action`) |
| `standards` | which analytic standards apply (confidence, reliability, estimative language) |
| `feedback` | the consumer feedback fields |

Catalogue item: `kind = "template"`, `action_effect = "read-only"`, `status` per product type.

### 3.2 A second kind: an analytic standard

`kind = "standard"`, pulled by ID (`STD-001`). Sections: `summary`, `levels` (ordered list of levels with labels and definitions), `usage` (when to apply, how to express).

### 3.3 A third kind: a consumer feedback record

`kind = "feedback"`, schema `publish-feedback/1` (TOML, written by a person). Fields: `product_id`, `product_sha256`, `question_id` (the ASQ question it answers), `answered` (boolean), `notes`, `by`, `date`.

### 3.4 The composed document: `publish-product/1`

Input: library records (HUNT findings, CLEAR after-action, HARDEN and ASSESS results, LEARN lessons, ASQ answers). Output: a filled product following the template's sections, with the standard's confidence and reliability labels applied.

### 3.5 Private parts

`bindings/<env>.toml`: audience lists, distribution rules, marking overrides. Kept outside every repository.

## 4. Inputs and outputs

| From | What | Record | To |
|---|---|---|---|
| HUNT | findings, gaps | that library's outcome record (name to confirm) | Longforms, Insights |
| CLEAR | after-action, handover | that library's outcome record (name to confirm) | Longforms, Stories |
| HARDEN | measures applied | that library's outcome record (name to confirm) | Updates, Highlights |
| ASSESS | check results | `assess-result/1` | Updates, Insights |
| LEARN | lessons | `improvement/1` | Longforms (lessons write-up) |
| ASQ | answers | proposed: not yet built | Briefs, Insights |
| Strat2Task | taskings, outcomes | that library's outcome record (name to confirm) | Updates |

Gaps nobody produces: ASQ answers (ASQ is not yet built); the outcome record names above are to be confirmed against each library. PUBLISH degrades: a product template names the input it expects; when none is supplied the product is `skeleton` with a gap note.

With nothing supplied: templates exist at `skeleton`, standards at `drafted`, feedback records are empty. One private overlay: `--context DIR` or `FAMILY_PRIVATE_DIR`, subfolder `publish/`.

## 5. Boundaries with neighbouring repositories

**CASE** holds the release gate and case custody. PUBLISH holds formats and standards only, takes no action, sends nothing. The line is: CASE decides when and whether to publish; PUBLISH says what a product looks like and what standards it meets.

**LEARN** owns lesson records (`improvement/1`). PUBLISH only writes them up for an audience as a Longform product. The line is: LEARN holds the structured record; PUBLISH holds the narrative format.

**ASQ** owns the question register. PUBLISH consumes answers (proposed: not yet built) to close questions via consumer feedback. The line is: ASQ holds questions and answers; PUBLISH holds the product that delivers them and the feedback that confirms delivery.

**LOADOUT** holds agents' equipment: workflows, SOPs, action catalogues. PUBLISH is not an agent tool; it is a format library. The line is: LOADOUT tells agents what to do; PUBLISH tells a person what a product looks like.

**GOALS** holds strategy content, objectives, authorities and lines of effort. PUBLISH does not hold strategy. The line is: GOALS says what to achieve; PUBLISH says how to write it up.

**PLANS** holds the prioritised plan across libraries. PUBLISH does not prioritise. The line is: PLANS says what is next; PUBLISH says what the output looks like.

**Strat2Task** is the chain engine. PUBLISH may consume taskings and outcomes as input to products. The line is: Strat2Task checks and turns strategy into tasks; PUBLISH turns completed work into products.

**HUNT, CLEAR, HARDEN, ASSESS** are plan libraries. PUBLISH consumes their outcomes as input. The line is: they plan and check; PUBLISH formats the result for an audience.

**PATH** is the pivot library. PUBLISH has no relationship with PATH.

## 6. Trust and review model

Status per product template and standard, computed from hash-named records: `skeleton` (template shell only), `drafted` (content written, unchecked), `reviewed` (a person not the author passed this hash), `tested` (used in production and the consumer feedback confirms it answered the question). A model may draft product text, labelled until a person accepts. A model's review never makes `reviewed`. Hostile text from packs, models, web and hand-overs is single printable lines with a danger screen. No command lines or product names in public content.

## 7. Risks

- **Premature product.** A template at `drafted` may encode a format nobody needs. Mitigation: templates start at `skeleton` and only advance when a real product is written.
- **Standards drift.** Confidence levels and estimative language vary by community. Mitigation: standards are data, versioned, and a person reviews before `reviewed`.
- **Feedback loop break.** If ASQ is not built, consumer feedback cannot close questions automatically. Mitigation: the feedback record names the question id; when ASQ exists it reads them.
- **Audience mismatch.** A product written for one audience may not serve another. Mitigation: the `audience` section is required and checked.
- **Marking leakage.** A product may carry a marking that does not match its content. Mitigation: marking is a required field, checked against the source records' markings.
- **Model-drafted text.** A model may write plausible but wrong analytic judgements. Mitigation: model text is labelled `suggested` until a person accepts.

## 8. Staged build plan

**Stage A (first slice):** the library by ID with the shared contract. `publish get`, `publish list`, `publish catalogue --json`, `publish describe --json`, MCP server. Skeleton templates for all six product types. One standard (confidence levels). Contract test copied from HUNT. Shippable when `publish catalogue --json` lists every template at `skeleton`.

**Stage B (first useful slice):** fill templates for incident report (Longform), hunt report (Longform), and status update (Update). Consumer feedback record. One more standard (source reliability). Shippable when a CLEAR after-action and a HUNT outcome can fill a Longform template end to end.

**Stage C (later):** Briefs, Insights, Stories, Highlights templates filled. Additional standards (estimative language). Integration with ASQ feedback. Integration with LEARN lesson write-up. Defer: automated product generation, distribution logic, audience management beyond a named role.

## 9. Owner decisions needed

1. **Token and package name.** Recommended: token `publish`, package `publish`, command `publish`.
2. **Template ID scheme.** Recommended: three-letter prefix per product type (`UPD-`, `BRF-`, `LGF-`, `INS-`, `STR-`, `HLG-`) with a number.
3. **Which standards to ship first.** Recommended: confidence levels and source reliability (the two most common in analytic products).
4. **Feedback record format.** Recommended: TOML, written by a person from a template code prints, checked by code.
5. **Does PUBLISH compose products or only serve templates?** Recommended: serve templates and standards in Stage A; compose in Stage B.
6. **Marking policy.** Recommended: each template declares a default marking; the binding may override per environment.
7. **Licences for referenced standards.** Recommended: reference ids only until checked, same rule as HARDEN's D3FEND references.
