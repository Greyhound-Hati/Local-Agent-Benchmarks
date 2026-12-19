# REQUIREMENTS.md template for local agent tasks

This is the structured task instruction template validated across eight assignments on a local Qwen 35B agent (3-bit quantization, RTX 3060 Ti, 8 GB VRAM). Each rule was tested with before/after measurements on comparable tasks. The template is model-agnostic — the rules address agent behavior patterns (context loss, redundant searches, missing synthesis) that occur across local models and quantization levels.

## Measured effects

| Phase | Rules added | Before | After | Key metric |
|-------|------------|--------|-------|------------|
| Structure (Tasks 1–4) | Write cadence, numbered steps, file paths, pre-seeded facts | 50 tool calls, 0 writes, task failed | 4 writes, clean completion | Task pass/fail |
| Efficiency (same task ×2) | Grep batching, negative-result discipline, targeted reads | 99 tool calls, 2 compressions, ~20 min | 28 tool calls, 0 compressions, 4:41 | −72% tool calls |
| Synthesis (Task 5, head-to-head) | Trace both paths, challenge docs, "so what?" step, contradiction = finding | 6:12, missed all synthesis targets | 2:52, hit all synthesis targets | Quality parity with cloud |
| Investigation (Task 7 → 8) | Don't re-confirm, batch follow-ups, tool budget per step | 61 tool calls, 1,670K tokens, 8:56 | 15 tool calls, 320K tokens, 3:11 | −75% tool calls |

Each phase was the only change between runs. Same model, same hardware, same (or comparable) task.

## The template

```markdown
# Task Title

Trust the stated facts. Start calling tools immediately.

## CRITICAL: Write cadence rule
After every 15 tool calls, you MUST write your current findings to the output file, even if incomplete.
If you have not written to the output file within your first 10 tool calls, stop and write what you have now.

## CRITICAL: Tool call efficiency
When searching for multiple patterns, combine them into a single grep command using alternation:
  grep -En 'pattern1|pattern2|pattern3' file.c
Do NOT make separate grep calls for each pattern.
When a tool returns more than 200 lines, extract only the relevant portions before making the next call.

## CRITICAL: Investigation discipline
Once a grep returns a result and you've written it down, do NOT re-run the same grep.
When a finding generates 3+ new questions, combine them into one grep/sed call before making any tool call.
Tool budget: each numbered step gets at most 10 tool calls.

## CRITICAL: Trace both paths
When you read a conditional branch, trace BOTH outcomes.
Ask: "What happens if this succeeds?" AND "What happens if this fails?"

## Known facts (from handoff)
- [pre-seeded findings the agent should verify, not rediscover]

## File paths
- [every file the agent needs, with full paths]

## Steps
1. [Step]. WRITE to output file.
2. [Step]. WRITE.
...

Step N-1 — Challenge reference docs: compare their claims against YOUR grep evidence.
Step N — Synthesis: given everything, what must be true? What is the minimum viable answer?

## Rules
1. Read before writing. Grep for every reference before documenting.
2. Wrong theory = poison. Flag contradictions rather than fabricating.
3. Contradicting a reference document with your own grep evidence IS a finding.
4. Partial work with honest limits beats fabricated completeness.
5. A negative search result is a fact. Write it down and move on.
6. WRITE EARLY, WRITE OFTEN.
```

## Why each rule exists

**Write cadence** — Without it, the agent explores until context compression destroys all findings. The baseline experiment hit 89 calls between writes and lost everything twice. This is the single highest-impact rule.

**Tool call efficiency** — The unoptimized baseline spent 19% of all tool calls re-searching for a single symbol that doesn't exist in the file, because context compression erased the negative result each time. Grep batching eliminates the redundancy at the tool-selection level.

**Investigation discipline** — On a broader investigation task, the agent re-grepped the same symbol 4+ times and didn't batch follow-up searches. These three rules reduced tool calls by 75% with no quality loss. One minor overcorrection observed: the agent avoided a targeted follow-up grep, treating it as "re-confirmation" when it was a new question. Refinement: "don't re-run the same grep for the same question — targeted follow-up searches for new questions are fine."

**Trace both paths** — Without this, the agent found a guard check but missed the retry-every-frame pattern hidden in the failure path. With it, found it immediately.

**Challenge reference docs** — Without this, the agent accepted an incorrect attribution from an existing document at face value. With it, the agent flagged the error with grep evidence. The "contradiction = finding" rule gives the agent explicit permission to challenge existing documentation — without it, models tend to defer to reference material even when their own evidence contradicts it.

**Pre-seeded facts** — On task retries, including previously discovered facts in a "What you will find" section saves approximately 40% of the exploration budget. The agent verifies instead of rediscovers.

## Adaptation notes

- The 15-call write cadence works for 262K context. Scale proportionally for larger or smaller windows.
- The 10-call tool budget per step assumes grep/read/write tools. Adjust if the agent has more or fewer tools.
- The synthesis step ("what must be true?") is task-type-agnostic but especially effective for analysis and investigation tasks.
- The template assumes the agent writes to a single output file. Adapt the write targets if the task produces multiple artifacts.

## Conditions

These rules were validated on Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS (3-bit, 35B total / 3B active MoE) running through Basaltere v2.0 + OpenMono.ai on consumer hardware. The specific timing results are not transferable. The claim is that structured task instructions measurably improve local agent output — the degree of improvement will vary with model, quantization, context size, and task type.

Research led by Jesse Walden; Claude designed the experiments and prepared this documentation.
