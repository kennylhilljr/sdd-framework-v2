# Results

Measured on 24 December 2026. The targets were written down first, in `bench/targets.json`. "Earlier" is the private framework this one was built to replace. Raw numbers are in `bench/results/`.

## Side by side

| Measure | Target | This one | Earlier | Target met |
| --- | --- | --- | --- | --- |
| Planted faults found by code | at least 75% | 21 of 45 (47%) | 3 of 45 (7%) | no |
| False alarms by code on clean specs | at most 10% | 5 of 15 (33%) | 0 of 15 | no |
| Planted faults found by code and a model together | at least 90% | 43 of 45 (96%) | 43 of 45 (96%) | yes |
| Words of spec and plan, median | at most half | 596 | 2,795 | yes |
| Model tokens, median | fewer | 85,174 | 163,574 | yes |
| Questions to the owner, median | no more | 8 | 24 | yes |
| Must requirements with a strong test, share | at least 90% | 34 of 34 (100%) | 39 of 44 (89%) | yes |
| Must requirements with a strong test, count | at least as many | 34 | 39 | no |
| Compiled jobs that fit Foreman | at least 1 | 13 of 13 | not measured | yes |

In these two rows, a requirement has a strong test when a passing test linked to it fails for at least one fault put in the code. The faults were spread over all the code and did not use the markers.

## Planted faults

A separate agent wrote three sets of specs with one planted fault each, plus clean specs. It did not see the checker's rules. Each set was committed before it was scored for the first time.

| Set | This one, faults found | This one, false alarms | Earlier, faults found | Earlier, false alarms |
| --- | --- | --- | --- | --- |
| First, before any tuning | 18 of 40 | 4 of 12 | 3 of 40 | 0 of 12 |
| Second, after tuning on the first | 26 of 45 | 5 of 15 | 5 of 45 | 1 of 15 |
| Third, after the checker was frozen | 21 of 45 | 5 of 15 | 3 of 45 | 0 of 15 |

The third row is the result. After tuning, the first two sets reached 32 of 40 and 31 of 45 with no false alarms, which shows how much of that gain was fitted to those sets. The checker was not tuned again after the third score.

By kind of fault, on the third set:

| Kind | This one | Earlier |
| --- | --- | --- |
| Contradiction | 3 of 15 | 0 of 15 |
| Vague wording | 4 of 9 | 0 of 9 |
| No visible result to test | 4 of 8 | 0 of 8 |
| Missing failure case | 6 of 8 | 0 of 8 |
| Open question left in | 4 of 5 | 3 of 5 |

One of the 21 catches named the wrong reason. For the earlier framework, any finding that its own clean template does not also produce was counted as a catch.

### With a model

One agent per framework read the third set and reported faults. Each found 43 of 45 with no false alarms, and both missed the same two. For this framework, the code rules added no catch that the model had missed, and they brought their 5 false alarms along. So a model review does most of the work here, and it does it equally well for either format. The value of the code rules is that they cost nothing, run offline and give the same answer twice.

## The same task twice

Three small projects were built from the same short request, once with each framework, by the same model.

| Project | Words | Tokens | Questions | Minutes | Strong tests | Extra faults noticed |
| --- | --- | --- | --- | --- | --- | --- |
| units, this one | 642 | 136,928 | 10 | 14 | 11 of 11 | 65 of 80 |
| units, earlier | 2,465 | 211,260 | 25 | 19 | 14 of 16 | 67 of 80 |
| counter, this one | 508 | 85,174 | 8 | 23 | 10 of 10 | 75 of 80 |
| counter, earlier | 2,848 | 143,465 | 12 | 6 | 11 of 13 | 66 of 80 |
| pantry, this one | 596 | 85,031 | 5 | 9 | 13 of 13 | 71 of 80 |
| pantry, earlier | 2,795 | 163,574 | 24 | 9 | 14 of 15 | 63 of 80 |

The last column breaks up to 80 places anywhere in the code, marked or not. In total this framework's tests noticed 211 of 240 and the earlier one's 196 of 240.

This framework was slower by the clock: a median of 14 minutes against 9. It also wrote down fewer must requirements, 34 against 44. The untested ones in the earlier framework's runs were all invariants.

## This repository's own tests

`sdd break sdd` made 206 changes to the marked code of 33 requirements, and the linked tests noticed 174. No requirement was weak. The first run found 12 weak ones, and their tests were rewritten. The command only breaks must requirements. The other ten items are seven `should` requirements and three limits, so this says nothing about them. The full list is in `bench/results/own-break.json`.

## Foreman

All 13 jobs of this repository's spec and of the example pass `bench/foreman_fit.py`. It checks the plan against the fields and limits Foreman had on the day of the test. No job was sent to Foreman, so this shows that the plan is well formed and says nothing about how a run would end.

## Importing real specs

The importer was run on the specs of three real projects. Those results are not published here, because the projects belong to their owner.

## Limits of these numbers

- Each project was built once per framework. With three projects and one run each, chance can explain small differences.
- One model family wrote the planted faults, read them and built the projects.
- Both builds ran on a machine whose own guard asks for a written reason before each new file, which costs tokens. The earlier framework writes more files, so it paid more often.
- The clock times include waiting for other work on the same machine.
- One build with this framework had to accept a false alarm about the word "urgent" by hand.
- The `--model` option was tested with a stand-in command. It has not been run against the real Claude or Codex command line tools.
- Network blocking was tested on macOS. The Linux path has not been run.
