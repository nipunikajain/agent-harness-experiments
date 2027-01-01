# Your AI Coding Agent Passed All the Tests. Did It Meet All Your Requirements?

| | |
| :- | :- |
| Author | Nipunika Jain |
| Publication | Peira Research |
| Series | Engineering Intelligence — Part 1 |
| Study type | Controlled reproduction of previously known findings |
| Subject | [Yoke](https://github.com/nipunikajain/yoke) |
| Evaluated revision | [`ea3aa8aa89227639a91095c3f9873d0083e81b97`](https://github.com/nipunikajain/yoke/tree/ea3aa8aa89227639a91095c3f9873d0083e81b97) |
| Release | [`peira-ei-01-v1.0.0`](https://github.com/nipunikajain/agent-harness-experiments/releases/tag/peira-ei-01-v1.0.0) |

## 1. Overview

Yoke is a set of scripts and rules placed around an AI coding agent. Before a piece of work
(a milestone) counts as done, the project plan must list what has to be true, as *claims*.
Each claim pairs a written requirement with a shell command that checks it. Yoke then does
three things:

- The **verifier** runs each claim's command and records the result as evidence.
- The **gate** refuses a commit that marks a milestone complete without valid evidence.
- The **audit** re-applies the gate's checks to the project's commit history.

This study asks whether that machinery can report success when a requirement was not met, or
when the command it ran was not the command the plan's author wrote.

It evaluates Yoke's deterministic verification infrastructure: ordinary scripts, with no
model involved. It does not evaluate an AI agent.

## 2. Research question

When Yoke accepts a milestone as verified:

1. Was the project's history one that its stated governance policy allows?
2. Did the verifier run the commands the plan's author intended, and were the written
   requirements met?

## 3. Experimental design

| Experiment | Scenarios | What varies |
| :- | :- | :- |
| Governance (claims-first) | 7 (S1 to S7) | The order and content of commits: claims written before, with or after the implementation; a claim weakened without approval; a plan still in draft |
| Verifier integrity | 23 (V01 to V23) | The Markdown of the claims table, and whether the tool under test prints 41 or the required 42 |

- **The test cases were deliberately constructed** to probe specific behaviour.
- **The runs were scripted, without model inference.** A script made every commit.
- **Expected outcomes were written down separately from Yoke.** Each requirement has its own
  check, which runs without any Yoke code.
- **Executed commands were logged by two different instruments** and compared with an
  uninstrumented run.
- **The full experiment was run twice** on one machine, from fresh clones, with identical
  classifications.
- **The outcomes were already known.** This is a controlled reproduction of earlier findings,
  not a blind test or an independent replication.

AI assistance was used in developing the investigation. No model took part in the recorded
runs.

## 4. Findings and scoring breakdown

**Governance.** Six of the seven histories (S2 to S7) break the stated policy. Yoke completed
all six, and its audit passed all six. S1 is the control for correct ordering, and was
accepted. It did not check the printed answer.

**Verifier integrity.** The original protocol flagged 10 of the 23 constructed cases as false
acceptances. Yoke's audit passed all ten. A later review of the same recorded observations
separated two different problems:

| Reading | Count | Cases |
| :- | -: | :- |
| Written requirement not met | 9 | V05, V06, V10, V12, V17, V18, V19, V20, V23 |
| Execution discrepancy | 8 | V05, V06, V10, V12, V14, V17, V20, V23 |
| Both | 7 | V05, V06, V10, V12, V17, V20, V23 |
| Distinct flagged acceptances | 10 | 9 + 8 − 7 |

- **V14 is an execution discrepancy only.** Yoke ran `true` instead of the intended
  comparison, but the written exit-status requirement was met.
- **V18 and V19 are unmet requirements only.** Yoke ran the supplied commands faithfully.
  Those commands exit successfully even though the requirement is not met.
- These counts cover accepted cases. Execution problems in rejected cases are not included.

The original classifications are preserved unchanged in both downloads, next to the reviewed
scoring. The review changed no input, run or recorded outcome.

## 5. Experimental evidence

**[Download `Peira-01-Evidence.xlsx`](https://github.com/nipunikajain/agent-harness-experiments/releases/download/peira-ei-01-v1.0.0/Peira-01-Evidence.xlsx)** (41 KB)

A workbook with a study overview, all seven governance scenarios, all 23 verifier scenarios,
the reviewed scoring, and selected execution transcripts from both runs. Its overview sheet
carries an earlier title of the article, "Who Verifies the Work of Your AI Coding Agents?".
It is the same study.

## 6. Complete reproduction package

**[Download `Yoke-Controlled-Reproduction.zip`](https://github.com/nipunikajain/agent-harness-experiments/releases/download/peira-ei-01-v1.0.0/Yoke-Controlled-Reproduction.zip)** (6.1 MB)

The methodology, frozen protocol, historical inputs, fixtures, scripts, recorded evidence from
both runs, machine-readable results, scoring clarification, terminal figures, limitations and
checksums.

## 7. Reproduction instructions

Check the downloads, with [`SHA256SUMS`](SHA256SUMS) in the same directory:

```bash
shasum -a 256 -c SHA256SUMS     # Linux: sha256sum -c SHA256SUMS
```

Check the package against its own published evidence. This needs no network access:

```bash
unzip Yoke-Controlled-Reproduction.zip
cd yoke-verification-study
make validate
```

Run the experiment yourself. This clones Yoke at the evaluated revision, and takes about three
minutes:

```bash
make setup
make reproduce
make validate                   # now also compares your run with the published one
make reproduce-case CASE=V05    # one scenario, with its transcript
```

You need `bash` 3.2+, `git` 2.32+, `jq` 1.6+, `python3` 3.8+ and `make`. No API key or model
is used. Only macOS on arm64 has been tested; Linux has not been run.

## 8. Methodological limitations

- **Not a failure rate.** The cases were chosen to probe edge conditions. The counts describe
  these inputs and do not estimate how often anything fails in real use.
- **Not a study of agents.** It does not evaluate the behaviour of Yoke's verifier agent, or
  of any coding agent. It tests the software such an agent invokes.
- **One revision.** It does not establish the reliability of later Yoke revisions, or of other
  tools.
- **Not blind.** The outcomes were known, and Yoke's source had been read, before the protocol
  was written.
- **One machine.** Both runs came from the same computer. They show repeatability there, not
  independent replication.
- **Judgement in scoring.** Deciding which command an author "intended" involves
  interpretation. In V09, for example, the study followed the intended command; under a rule
  that malformed input must be refused, Yoke's rejection would be appropriate.
- **Author's own project.** Yoke and this study share an author.

The package's `LIMITATIONS.md` has the full list.

## 9. Source revision

- Repository: <https://github.com/nipunikajain/yoke>
- Evaluated commit: [`ea3aa8aa89227639a91095c3f9873d0083e81b97`](https://github.com/nipunikajain/yoke/commit/ea3aa8aa89227639a91095c3f9873d0083e81b97)

Yoke itself is not redistributed here. `make setup` clones it and stops if the commit does not
match.

## 10. Citation and attribution

> Jain, N. (2026). *Your AI Coding Agent Passed All the Tests. Did It Meet All Your
> Requirements?* Evidence and reproduction package, version 1.0.0. Peira Research, Engineering
> Intelligence — Part 1.
> <https://github.com/nipunikajain/agent-harness-experiments/releases/tag/peira-ei-01-v1.0.0>

Machine-readable metadata: [`CITATION.cff`](CITATION.cff). Yoke is a separate, MIT-licensed
project; the package quotes short excerpts of its source with line references.
