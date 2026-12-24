# Research

Read on 24 December 2026. Facts carry a link or name the file they came from. Judgment is marked as judgment.

## The problems, checked one by one

The earlier framework is private, so this page describes its behavior and quotes nothing from it. Foreman, the system that will use the specs, is public: https://github.com/kennylhilljr/foreman

| Problem | What the check found |
| --- | --- |
| Too heavy for one person | Confirmed. Foreman's PRD lists what it left out: component PRDs, the scope map, decision owner tags, several approvers and more (`docs/prd/PRD-v1.md`). The earlier framework's component template alone is about 1,300 words before anyone fills it in |
| The trail stops at documents | Confirmed. The issue fields in Foreman's `schemas/plan.json` are key, title, body, files, depends_on, risk and acceptance. None holds a requirement ID, and extra fields are refused |
| Checks prove links, not meaning | Confirmed. The earlier checker looks for an ID in a comment near a test. A test that asserts nothing counts as linked |
| Approval is a typed line | Confirmed. It is a front matter value. Nothing ties it to the text that was approved |
| Contradictions found late | Confirmed. The builder of one real project wrote down six contradictions in its approved spec during its first job. The earlier checker has no rule that compares two requirements |
| Commands not proven to run | Confirmed in part. Two Foreman commits fix this kind of stall: `86b7ca0` (missing pytest) and `9b04589` (blocked home folder). No record of the submodule stall was found in the repository, so that one rests on the owner's account |
| Agents trusted about themselves | Confirmed in the code. Foreman's `policy.facts` adds any category the builder claims to the set found from file paths, so a wrong claim raises the risk and stops the job. The three stopped changes themselves are in private logs and were not checked |
| CI cost | Confirmed. The earlier workflow is a matrix of three systems and two Node versions, so six jobs. In three sampled runs each job took under a minute. At the listed rates of $0.006 for Linux, $0.010 for Windows and $0.062 for macOS per minute, and one billed minute per job, macOS is 79% of the cost. Rates: https://docs.github.com/en/billing/reference/actions-runner-pricing |

Two more findings from reading Foreman's code shaped the design:

- Foreman holds back a job only when a running job names the same path exactly (`Engine.blocked`). A wildcard in `files` would not protect anything, so this format allows exact paths only.
- The commit message and pull request start from the job title. Putting requirement IDs in the title carries them into both with no change to Foreman.

## Public work on the same problem

### GitHub Spec Kit

- It guides an agent through a constitution, a spec, a plan and tasks, then a build. https://github.com/github/spec-kit
- Its spec template numbers requirements `FR-001` and marks unknowns with `NEEDS CLARIFICATION`. https://github.com/github/spec-kit/blob/main/templates/spec-template.md
- Its analysis step looks for duplicates, vague words, gaps and conflicts. It is a prompt that a model follows, and it reports without changing files. https://github.com/github/spec-kit/blob/main/templates/commands/analyze.md
- Its task template says tests are optional unless the spec asks for them. https://github.com/github/spec-kit/blob/main/templates/tasks-template.md

Judgment: the categories in the analysis step are right. Exact rules should be code, so that a result is the same twice and costs nothing.

### OpenSpec

- Current behavior lives in `specs/`, and each proposed change is a folder of added, modified and removed requirements. It has no phase gates by design. https://github.com/Fission-AI/OpenSpec/blob/main/docs/concepts.md
- It recommends a light spec for most changes and a full one for higher risk. Same page.
- Its command line tool has JSON output meant for agents. https://github.com/Fission-AI/OpenSpec/blob/main/docs/cli.md

Judgment: the light default is right for one person. Requirements are identified by heading text in the documented format, so a rename breaks the trail. This design uses fixed IDs.

### Kiro

- Each spec makes three files: requirements, design and tasks. Independent tasks run in parallel in waves. https://kiro.dev/docs/specs/
- Requirements use EARS, and a separate step analyzes them for inconsistencies, ambiguities and gaps. https://kiro.dev/docs/specs/feature-specs/
- It can turn requirements into property tests that try many random inputs, and says plainly that these are evidence and not proof. https://kiro.dev/docs/specs/correctness/

Judgment: linking each test back to its requirement is the useful part. Generated property tests need a library for each language, so they are left out here.

### EARS

- Five sentence patterns: always true, state (While), event (When), option (Where) and unwanted behavior (If, then). A requirement has at most one trigger and names one system. https://alistairmavin.com/ears/

Judgment: the split between When and If gives a checker something exact to work with. Every When can be asked which If covers its failure.

### Studies

- A checker for "requirements smells", such as vague words, had an average precision of 59% and recall of 82% on real documents. https://arxiv.org/abs/1611.08847
- A study of almost 15 million code mutants found that developers who saw mutants wrote more and better tests, and that mutants are linked to real faults. https://arxiv.org/abs/2103.07189

Judgment: word lists produce false alarms at that precision, so each finding needs a cheap, visible way to be accepted. Breaking code on purpose is worth its run time for the few requirements that matter most.

## What this led to

1. One file per spec, in one of three sizes.
2. Every event requirement names its failure case.
3. Code reports what it can decide. A model's opinion is optional, listed apart, and never blocks.
4. Approval is a hash of the text. A signature can be required.
5. IDs live in test names, so every test runner's report carries the trail.
6. The tool runs the tests itself in a clean copy, and breaks the code to see whether they notice.
