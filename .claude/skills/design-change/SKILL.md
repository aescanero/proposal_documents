---
name: design-change
description: The workflow for any change to the design specification — a reference document, a proposal, the registry, the risk register, the glossary or CLAUDE.md — including turning what an implementation taught into a design change. Use whenever the specification itself changes, before editing.
argument-hint: "[what changes]"
---

# Changing the design

This repository is the normative specification. A change to it is a design decision and runs in the main session; only the mechanical steps are delegated (see `CLAUDE.md`, "Delegation and model cost").

## 1. Frame it

- **State the change as a fact about the design.** Never where it was learned, who reported it, or which deployment, client or repository showed it. "The plan identity never holds `roles/viewer`", not "the deployment found that…".
- Find every place it lands: `grep -rn` the identifiers involved across `docs/en/`, `registry/`, `schemas/`, `CLAUDE.md`. Reference documents cross-reference each other by section (`AM §5.1`, `architecture §13.3`); a change in one usually moves two or three others, the risk register and the glossary.
- **Plan first** when the change touches a document that regresses easily — `CLAUDE.md`, the architecture document, the risk register, a proposal with decision ids (DZ, DX, DH…) other documents cite. Write the plan, list every file and section, and get it agreed before editing.

## 2. Review it as a security engineer

For each change ask, and write the answer into the document where it matters:
- What identity can now do what it could not before? Is it bounded (by role, by prefix, by condition)?
- What crosses an environment, project or trust boundary? Does a name, a KSA, a DNS zone or a state key now collide between environments?
- What fails silently? A gate that cannot run reports success — every new check must prove it evaluated something.
- Does it add or retire a risk? Update `risk-register.md` (id, domain, likelihood, impact, mitigation) and the counts quoted elsewhere.

## 3. Write it

| Kind | Written first in | Then |
|---|---|---|
| Reference documents (`docs/<lang>/*.md`), `CLAUDE.md`, READMEs | English | Spanish |
| Proposals (`docs/<lang>/proposals/`) | Spanish | English |

- Both languages change in the same pull request. The second copy can be delegated to the `translator` agent; review what it returns.
- Identifiers and file names stay in English in both copies; diagrams are rendered per language with the generator next to them.
- A registry change regenerates the schema enums — never hand-edit an `enum`.
- Settled decisions in `CLAUDE.md` are not reopened without a reason recorded in the same change.

## 4. Check and ship

Run `/bilingual-sync`, `/leak-sweep` and `/repo-validate`. Read their reports and verify any finding yourself before acting. Then `/ship-pr`.
