# Business Logic Model: U3 Agent and Question Service

The rules named here (BR-U3-n) are in `business-rules.md`, and the types are in `domain-entities.md`. The design is built on U2 as it stands after change request UC-3 (local merge commit 1628379 of 2026-12-15, not pushed). U2 after UC-3 is not yet approved by its owner (plan Question 1 C). Parts changed by the final detail review of 2026-12-15 are marked *Revised in review R1*; Section 16 of the business rules lists the changes. Xihe Xu approved the design on 2026-12-15T21:39:00Z with supplementary requirements (business rules, Section 17).

## 1. Where U3 Sits

U3 turns one question into events. It uses U0 (domain types, settings, the chat model), U1 (stores and index), and U2 (tools, evidence record, answer schema, answer check). U4 calls `QuestionService.ask` and `clear` and nothing else. U3 never imports `api` or `ui` code.

## 2. Modules

| Module | Content |
| --- | --- |
| `agent/prompts.py` | `SYSTEM_PROMPT` (business rules, Section 13.1); `QuestionFacts` and `build_facts`; `render_system_prompt`; `build_retry_message`; `build_format_retry_message`; `render_checked_answer` (Section 14) |
| `agent/middleware.py` | The five middleware of BR-U3-12, `ToolGateState`, `build_middleware`, `ToolFailure`, `ModelCallFailed`, `QuestionStopped`; `call_key` and `drop_repeated_passages` *(UC-7)* |
| `agent/factory.py` | `build_agent(model, checkpointer, *, run_limit, system_prompt, tool_lock, gate_state, prompt)`; `prompt` renders the system message for the calls that are left *(UC-7)* |
| `agent/steps.py` | Step descriptions (business rules, Section 9), `returned_ids`, `blocked_calls`, `token_usage`, and a small step recorder that numbers steps and measures `elapsed_ms` |
| `agent/conversations.py` | `Conversation`, `ConversationRegistry`, `ConversationBusy` |
| `agent/run_log.py` | `RunLogWriter`: JSON encoding, redaction, one file per UTC day |
| `agent/service.py` | `QuestionService`, `QuestionRun`, `finish` (Section 3.2), the roll-back, the error codes and messages |
| `agent/tables.py` | *(UC-7)* The rows of the tables in a passage (`table_rows`); the table guard that adds `table_wrong_row`, `table_wrong_year`, and `table_wrong_scale` to the result of the answer check (`with_table_failures`); the rows for the retry message (`related_rows`) |
| `agent/wording.py` | *(UC-7)* `plain_wording`: year numbers in gap topics, topics, and suggestions written in words that follow from the selection |
| `agent/live_check.py` | The live check of Question 23, run by hand only |

## 3. The Flow of `ask(request)`

Every request goes through the same phases: `created`, `validated`, `admitted`, `running`, and `finalized` (BR-U3-81, BR-U3-82). It can end in any phase, and it always ends through `finish` (Section 3.2).

*Revised in review R1. In the first version, `INVALID_QUESTION` and `CONVERSATION_BUSY` were returned before a run ID and a start time existed, and the conversation was released in a `finally` block that also ran for a request that had never acquired it.*

### 3.1 Steps

1. **Create the run** (phase `created`). The first statement of `ask` makes the `QuestionRun`: `run_id`, `started_at`, and the clock. Nothing has been read or changed yet, so every request has its own run ID and times.
2. **Check the question** (phase `validated`). Strip it. If it is empty or longer than 1,000 characters, call `finish` with `INVALID_QUESTION`, yield the `ErrorEvent` with the conversation ID that was sent, and stop. No conversation is resolved, made, closed, or deleted (BR-U3-80).
3. **Open the conversation** (phase `admitted`). Call `registry.start_question(conversation_id, selection, run_id)`. It resolves the conversation by BR-U3-40 and makes this run its holder.
   - If another run holds the conversation, it raises `ConversationBusy`. Call `finish` with `CONVERSATION_BUSY`, yield the `ErrorEvent` with the ID that was sent, and stop. This request never held the conversation, so it releases nothing, and the running question is not affected.
   - Otherwise keep the conversation in the run and set `run.acquired`.
4. **Prepare the question** (phase `running`).
   - Record the IDs of the thread's messages and take a deep copy of the evidence record (for the roll-back of BR-U3-51), together with the lengths of `faults()` and `anomalies()`.
   - Build `AnswerChecker(selection)`, `QuestionFacts`, and the `ToolGateState` of the question: limit 10, count 0, no call seen, stop flag off.
5. **Attempt 1.**
   - Build the agent with `run_limit=10` and the system prompt with "Tool calls you may make now: 10". *(UC-7)* The agent also gets the renderer of the prompt: before every model request the facts line is written again with the calls left at that moment (BR-U3-99).
   - Stream `{"messages": [HumanMessage(question, id="q-{run_id}")]}` with the run config of BR-U3-5 and an `AgentContext` built from the stores and the conversation's evidence record.
   - Handle each chunk as in Section 4.
6. **Read the answer.** Take the `structured_response` of the last model update of the attempt (BR-U3-32). Yield the `ANSWER_CHECK` step and run the check. *(UC-7)* The check has three parts in this order: (a) `plain_wording(answer, selection)` writes year numbers in topics and suggestions in words (BR-U3-106); (b) `check(answer, evidence)` of U2, unchanged; (c) `with_table_failures(result, answer, evidence)` adds the failures of the table guard and removes none (BR-U3-103, BR-U3-104, BR-U3-110). The same three parts run for the second attempt.
7. **Decide (BR-U3-34).**
   - If the check passed, go to step 9 with `attempt=1`.
   - If the check failed, or the answer was missing or unreadable, go to step 8.
8. **Attempt 2.**
   - Yield the `SECOND_ATTEMPT` step, with the wording of its case.
   - Set `remaining = 10 - gate_state.counted` (BR-U3-70) and build the agent with `run_limit=remaining`. When `remaining` is 0, the agent has no tools from its first model call (BR-U3-9).
   - Stream the retry message of Section 14.1 or 14.2 of the business rules as `HumanMessage(id="retry-{run_id}")`. *(UC-7)* After a failed check it holds, for each failed item, the table rows of the evidence that the item is about (BR-U3-105).
   - Handle chunks as in Section 4, read the answer, yield `ANSWER_CHECK`, and run the check.
   - An unreadable answer here ends the question with `ANSWER_FORMAT_ERROR` (Section 7).
9. **Build the shown answer.** Call `build_checked_answer(answer, result, evidence, limit_reached, attempt)`.
10. **Clean the thread** as in Section 8.
11. **Finish.** Call `finish` with the outcome "answered": it writes the log line and releases the conversation.
12. **Answer.** Yield `AnswerEvent(conversation_id, selection, checked_answer, steps, limit_reached)`.

Every exception in steps 4 to 10 is mapped to an error code (Section 7). `finish` is called with that code, and then the `ErrorEvent` is yielded.

Before it handles a stream event in steps 5 and 8, and before step 9, the service reads `conversation.closed`. When it is set, the question ends with `CONVERSATION_CLOSED` (BR-U3-78).

### 3.2 `finish`: the One End of Every Request

`finish(run, outcome)` is the only code that writes the log line and the only code that releases a conversation. It does nothing when `run.finalized` is set.

| Outcome | What `finish` does, in this order | Event after `finish` |
| --- | --- | --- |
| Answered | 1. Build the `RunRecord` with `status=answered`. 2. Write the log line. 3. Release the conversation. 4. Set `finalized` | `AnswerEvent` |
| Error before admission: `INVALID_QUESTION`, `CONVERSATION_BUSY` | 1. Build the record (BR-U3-85). 2. Write the log line. 3. Set `finalized`. Nothing is rolled back or released, because nothing was held | `ErrorEvent` with the ID that was sent |
| Error after admission: `MODEL_ERROR`, `ANSWER_FORMAT_ERROR`, `LIBRARY_FAULT`, `TOOL_FAILURE`, `INTERNAL_ERROR`, `CONVERSATION_CLOSED` | 1. Set the stop flag and close the agent stream if it is open. 2. Take the faults and anomalies of the question into the run. 3. Roll back (Section 7). 4. Build the record and write the log line. 5. Release the conversation. 6. Set `finalized` | `ErrorEvent` with the steps so far |
| Cancelled: the generator is closed before `finalized` | The steps of the error row that fits the phase of the request, with `status=cancelled` and the code `CANCELLED` | None |

What follows from this order:

- **One line for each request.** The log line is written inside `finish`, and `finish` takes effect once. A test counts the lines (UT-Q8).
- **A finished request is never cancelled.** When the caller closes the generator at the final event or after it, `finish` finds `finalized` set and does nothing. A request that ended with an `ErrorEvent` is therefore never logged a second time as `CANCELLED` (UT-Q10).
- **The conversation is free when the final event arrives.** The release comes before the final `yield`, so a page that stops reading after the final event leaves no conversation busy.
- **Only the holder releases.** `finish` calls `registry.finish_question(conversation, run_id)` only when `run.acquired` is set, and the registry releases only when the conversation is held by that `run_id` (BR-U3-84). A request that got `CONVERSATION_BUSY` or `INVALID_QUESTION` cannot release anything (UT-Q9, UT-C11).
- **The release cannot be skipped.** Inside `finish` the release is in a `finally` block, so a failed roll-back or a failed log write still frees the conversation.

The structure of `ask`, in outline:

```text
ask(request):
    run = new QuestionRun               # step 1: run_id, started_at, clock
    try:
        outcome = answer(run, request)  # steps 2 to 10; yields StepEvents; every exception becomes an error outcome
        finish(run, outcome)            # log line; roll-back if needed; release if held
        yield outcome.final_event       # AnswerEvent or ErrorEvent
    when the generator is closed:
        finish(run, cancelled)          # no effect when the run is already finalized
```

## 4. Handling the Stream of One Attempt

| Chunk | What the service does |
| --- | --- |
| custom `tool_started` | Describe the call (business rules, Section 9) and add a step: `SEARCH`, `READ_SECTION`, `FIGURE_LOOKUP`, or `CALCULATION`. Yield its `StepEvent`. Open a `ToolCallRecord` with `status=ok` |
| custom `tool_finished` | Fill in the open record: returned IDs, duration, status. If the status is `error`, add a `TOOL_ERROR` step with the wording for its code and yield it |
| custom `tool_refused` | The gate did not run a tool (BR-U3-69 to BR-U3-71). For `REPEATED_CALL`: add a `ToolCallRecord` with `status=repeated`, that code, and duration 0. For `UNKNOWN_TOOL`: add one with `status=error` and that code. In both cases add a `TOOL_ERROR` step and yield it. For the limit guard: handle the call as a blocked call (the row of the limit update) and log the anomaly |
| update of the `model` node | Read the model message and record its token usage. Keep its tool calls, so that blocked calls can be named. If it carries `structured_response`, keep it as the answer of the attempt and keep its JSON text as a draft |
| update of `ToolCallLimitMiddleware.after_model` | For each tool message with the text of a blocked call: make a `ToolCallRecord` with `status=blocked` and the name and arguments taken from the model message, and hold it; set `limit_reached`. Note the calls of the same model message that were allowed: they have not run yet. If there are none, release at once (below) *Changed by UC-6 (P-3), BR-U3-54* |
| update of the `tools` node | One update comes for each call that ran or was refused, after it ended. Take its call out of the allowed calls that are waiting. When none is waiting, release: add the held records to the log after the calls that ran, and add the `LIMIT_REACHED` step once for the question and yield it. A release also happens before the next `model` update, at the end of an attempt, and when the question ends with an error; a cancelled question adds the held records to its log line without a step *Changed by UC-6 (P-3)* |
| the stream raises | Close the open `ToolCallRecord`, if there is one, with `status=failed` and the time so far; with `max_concurrency=1` at most one record is open. For an unreadable answer, take the text and the token usage from the model message that `StructuredOutputValidationError` carries. Then go to Section 7 |

The step numbers run on across both attempts (BR-U3-55).

The number of counted calls is not derived from these chunks. The gate keeps it in `ToolGateState.counted` (BR-U3-70), and the service reads it when an attempt has ended.

Before it handles a chunk, the service reads `conversation.closed` (BR-U3-78).

## 5. Middleware: Order and What Each Call Goes Through

The list is: limit, answer at the limit, context window, guard, tool gate (BR-U3-12). *Revised in review R1: the guard is now the innermost of the hooks that wrap a model call.*

**One model call:**

1. `AnswerAtLimitMiddleware` (outermost) reads the run count of `ToolCallLimitMiddleware` from the state. If the run limit is 0, or the count is above the limit, it overrides the request with `tools=[]` (BR-U3-9). *(UC-7)* It does the same when two repeats were refused in this attempt (BR-U3-101). It then renders the system message with the calls that are left, `ToolGateState.remaining()`, or with none when the tools are out, and overrides the system message of the request (BR-U3-99). When the budget is used up and no call was blocked, the line says none and the tools stay bound (BR-U3-100).
2. `ContextWindowMiddleware` replaces the tool results older than the previous question in the request (BR-U3-50). *(UC-7)* It then writes each passage out once: a passage that an earlier tool result of the request gives in full keeps its heading line, and its text becomes one line (BR-U3-102). The thread and the evidence record are not changed.
3. `ModelCallGuardMiddleware` (innermost) calls the model with the strict answer schema bound and turns a failure of that call into `ModelCallFailed`. A `StructuredOutputValidationError` passes through unchanged. An exception raised in step 1 or 2 does not pass through the guard and becomes `INTERNAL_ERROR`.
4. After the call, `ToolCallLimitMiddleware.after_model` counts the requested calls and blocks those beyond `run_limit`: the first calls of the message are permitted, and the later ones are blocked.

**One tool call** (only calls that were not blocked). `ToolGateMiddleware` does this while it holds the conversation's lock. With `max_concurrency=1` there is no wait, and the lock is a second guard.

1. If the stop flag of the question is set, it runs nothing and raises `QuestionStopped`. The flag is set by a cancel, by an error, and when the conversation is closed (BR-U3-78, BR-U3-83).
2. If `ToolGateState.counted` already equals the limit of the question, the call is neither run nor counted: the limit guard of BR-U3-70 answers it like a blocked call. Otherwise it adds 1 to `counted`.
3. If the same tool was already called with the same arguments in this question and the result cannot be different, it writes `tool_refused` and returns the `REPEATED_CALL` message (BR-U3-69). The tool is not run. *(UC-7)* The IDs in `operand_sources` are compared exactly, so a calculation with a corrected ID is a new call (BR-U3-98), and the gate counts the refused repeats of the question for BR-U3-101. A calculation that returned an error is run again when one of its sources has been added to the evidence since (BR-U3-87); for this the gate reads the evidence record of the run context.
4. If the tool name does not exist, it writes `tool_refused` and lets LangChain return its error message (BR-U3-71).
5. Otherwise it writes `tool_started` and runs the tool:
   - A result goes back as it is, with `tool_finished` status `ok`.
   - A `LibraryFault` is raised again.
   - Another `ToolError` becomes the tool message `{code}: {message}` with status `error`, and `tool_finished` status `error`.
   - Arguments that do not fit the tool become LangChain's error tool message, with code `INVALID_ARGUMENTS`.
   - Any other exception becomes `ToolFailure`.
6. It releases the lock.

## 6. Tool-Budget Management

"Counted" means that the call passed the limit and reached the tool gate (BR-U3-6). `limit_reached` is true when at least one call of the question was blocked (BR-U3-10, Question 5 B). *Revised in review R1: cases 3 and 5 to 13 were added.*

| No. | Case | Attempt 1 | Attempt 2 | `limit_reached` | Note shown |
| --- | --- | --- | --- | --- | --- |
| 1 | The answer passes after 4 calls | 4 counted | none | false | none |
| 2 | The check fails after 7 calls | 7 counted | run limit 3; the agent may make 3 more calls | true only if a call is blocked in attempt 2 | as `limit_reached` |
| 3 | One model message asks for 3 calls when all 10 remain | the 3 calls run one after another, in the order written; 3 counted | as case 1 or 2 | false | none |
| 4 | One model message asks for 3 calls when 2 remain | the first 2 run in order, and the third is blocked; the next model call has no tools and writes the answer | if the check fails: run limit 0 | true | the limit note of U2 |
| 5 | Exactly 10 calls are used, the agent then answers without asking for more, and the answer passes | 10 counted, none blocked | none | false | none: the agent had finished |
| 6 | Exactly 10 calls are used, and the agent asks for an 11th | 10 counted, 1 blocked; a `LIMIT_REACHED` step; the next model call has no tools and writes the answer | if the check fails: run limit 0 | true | the limit note |
| 7 | Exactly 10 calls are used, the agent answers, and the check fails | 10 counted, none blocked | run limit 0: no tools from the first model call; the facts block says "none"; the retry message says that no call is left; the `SECOND_ATTEMPT` step says "from the evidence already found". No tool step can be added. What fails the second check is removed | false | none; the removed items appear as gap lines |
| 8 | The second attempt has 3 calls left, and one message asks for 5 | 7 counted | the first 3 run in order, and 2 are blocked; a `LIMIT_REACHED` step if it is the first of the question; the next model call has no tools | true | the limit note |
| 9 | The second attempt has run limit 0, and the model still returns a tool call | 10 counted | the call is blocked by the middleware and never reaches the gate; the next model call again has no tools. A provider cannot return a tool call when no tool is bound, so this occurs only with a scripted model. The recursion guard of BR-U3-5 ends a model that never answers with `INTERNAL_ERROR` | true | the limit note |
| 10 | The first answer is unreadable after 6 calls | 6 counted | run limit 4; the reason of the second attempt is `invalid_answer` | as case 2 | as `limit_reached` |
| 11 | A repeated call when 1 call remains | the repeat is refused, and it counts as the 10th call (BR-U3-69) | as case 5, 6, or 7 | false unless a later call is blocked | as `limit_reached` |
| 12 | Calls are blocked in both attempts | a `LIMIT_REACHED` step for the first blocked call | no second `LIMIT_REACHED` step; the blocked calls are logged | true | the limit note, once |
| 13 | The two counters disagree (a defect) | the gate does not run a call when `counted` is already 10; the call is logged as `blocked` with the anomaly `limit guard used` | the same | true | the limit note |
| 14 | A calculation fails because one of its sources is not in the evidence; the agent retrieves that source and asks for the same calculation again | the first calculation, the look-up, and the second calculation each run and count: 3 counted. If the same calculation is asked for again before the source is there, it is refused and counts (BR-U3-87) | the same rule, with the one counter | false | none |
| 15 | *(UC-7)* Two repeats are refused in one attempt | the two repeats count; from the next model request of the attempt the tools are out and the facts line says none, so the model writes the answer; no `LIMIT_REACHED` step; the log holds the anomaly `repeat stop used` (BR-U3-101) | if the check fails and calls are left: the tools are bound again | false unless a call is blocked | none |
| 16 | *(UC-7)* A calculation names an evidence ID with a wrong letter case, then the corrected ID | both run and count: the first returns `UNSUPPORTED_OPERAND`, the second its result; neither is a repeat (BR-U3-98) | the same rule | false | none |

Over both attempts, at most 10 calls are counted and at most 10 tools run (property test UT-M8). The run log gives four numbers for each question: the calls executed, the repeats refused, the calls blocked, and the budget used, which is the first two together (BR-U3-88). Since the answer is not a tool call, it is never blocked (fact F1 of the plan).

*(UC-7)* The model is told the budget before every model request and not once for an attempt: the facts line counts down with each counted call, for example 2, 1, none (BR-U3-99). Cases 5 to 7 are unchanged by this: a budget that is used up without a blocked call shows no limit note (BR-U3-100).

## 7. Error-Handling Flows

| Where | Cause | The user sees | Thread and evidence | Run log |
| --- | --- | --- | --- | --- |
| Before admission | The question is empty or too long | `ErrorEvent(INVALID_QUESTION)` | Untouched; no conversation is opened | One line with its own `run_id`; no steps |
| Before admission | The conversation is held by another run | `ErrorEvent(CONVERSATION_BUSY)` at once | Untouched; the running question goes on | One line with its own `run_id`; `error_code=CONVERSATION_BUSY` |
| Inside a tool | `ToolError` that the model can correct | A `TOOL_ERROR` step; the agent goes on | Kept | The call with `status=error` and its code |
| At the tool gate | A repeated call, or a tool name that does not exist | A `TOOL_ERROR` step; the agent goes on | Kept; the exchange of a repeated call is removed when the thread is cleaned | The call with `status=repeated` and the code `REPEATED_CALL`, or with `status=error` and the code `UNKNOWN_TOOL` |
| Inside a tool | `LibraryFault` | `ErrorEvent(LIBRARY_FAULT)` with the steps so far | Rolled back | The call with `status=failed`; the faults and anomalies of the question; the error |
| Inside a tool | Any other exception | `ErrorEvent(TOOL_FAILURE)` | Rolled back | The call with `status=failed`, the exception type, and the redacted text |
| Model call, attempt 1 | Fails after 60-second timeout and 2 retries | `ErrorEvent(MODEL_ERROR)` | Rolled back | The error |
| Model call, attempt 2 | Fails after its retries | `ErrorEvent(MODEL_ERROR)` | Rolled back | The first draft, its check result, and the error |
| Answer of attempt 1 | Missing or unreadable | A `SECOND_ATTEMPT` step; attempt 2 runs | Kept | The unreadable text as a draft; its summary in `output_errors` |
| Answer of attempt 2 | Missing or unreadable | `ErrorEvent(ANSWER_FORMAT_ERROR)` | Rolled back | Both drafts and both summaries |
| Registry | The conversation is cleared or left while its question runs | `ErrorEvent(CONVERSATION_CLOSED)`; never an answer | Deleted when the holder releases | `status=cancelled`, `error_code=CONVERSATION_CLOSED` |
| Anywhere else | Unexpected exception, including the recursion guard and a defect in a middleware | `ErrorEvent(INTERNAL_ERROR)` | Rolled back | The exception type and its redacted text |
| Caller | Stops reading the events before the request is finalized | Nothing more | Rolled back | `status=cancelled`, `error_code=CANCELLED` |
| Caller | Stops reading at the final event or after it | Nothing more | As the finished request left them | Nothing more; the line of the finished request is the only one |
| Roll-back | A step of the roll-back raises | The `ErrorEvent` of the failure that started it | The conversation is deleted (BR-U3-79) | `conversation_reset=true` |

**Roll-back (BR-U3-51, BR-U3-79).** *Revised in review R1 after an offline probe.*

1. Set the stop flag of the question and close the agent stream. Closing waits for a tool that is running. The stop flag keeps the other calls of the same model message from running: in the probe, without the flag, the second call of a batch still ran after the caller had stopped reading.
2. Write an empty update to the thread: `update_state(config, {"messages": []})`. LangGraph holds a tool result of an unfinished step as a pending write, and its message has no fixed ID yet. This update writes it into the thread. In the probe, a removal by ID without this step failed with "Attempting to delete a message with an ID that doesn't exist".
3. Read the thread and remove, with `RemoveMessage`, every message whose ID was not there when the question started. This also removes a tool call that was left without a result (fact F8).
4. Put the evidence copy back into the conversation.
5. If one of these steps raises, delete the conversation (BR-U3-79). A conversation is never left half rolled back.

The probe of 2026-12-15 ran steps 2 and 3 for a cancel during a batch of two calls and for a failure in the second call of a batch, each for a first and for a later question of a conversation. In all four cases the thread then held exactly the messages it had before the question, and the next question was answered normally. Copying the checkpoint from before the question (`as_node="__copy__"`) gave the same result; it is not used, because it depends on a less documented feature.

### 7.1 What the Next Question Can See

| Event | Thread | Evidence record | Registry | What the next question sees |
| --- | --- | --- | --- | --- |
| A question is answered | The question, the executed calls with their results, and the compact checked answer. No draft, no retry message, no blocked or repeated exchange | Kept: every item the tools returned | The same conversation | The earlier turns and their evidence (FR-3.4, FR-8.5) |
| Change of company | The old thread is deleted, at once or when its running question has stopped | The old record is deleted; the new conversation starts with an empty record | A new conversation ID and thread ID; the old ID is unknown from that moment | Nothing of the old company: no message, no evidence ID, no facts block. An old ID cited in the new conversation fails the check |
| Change of fiscal years, same company | As above | As above | As above | Nothing of the old selection, also for a year that is in both selections |
| Change back to an earlier selection | As above | As above | A new conversation again | Nothing (US-2.2 AC5) |
| `clear` | Deleted | Deleted | The entry is deleted; the ID is unknown | Nothing; the next question is answered on its own (US-3.2 AC3) |
| Model failure, in attempt 1 or 2 | Rolled back to the state before the question | Replaced by the copy from before the question: items, calculation counter, faults, anomalies, and the lists of different values | Kept and released | The turns before the failed question. No tool result, draft, retry message, or error text of the failed question |
| `LIBRARY_FAULT` or `TOOL_FAILURE` | Rolled back | Replaced by the copy; the fault is in the run log only | Kept and released | As above. A later question fails only if one of its own calls meets the fault (BR-U3-17) |
| `ANSWER_FORMAT_ERROR` or `INTERNAL_ERROR` | Rolled back | Replaced by the copy | Kept and released | As above |
| Cancel by the caller | Rolled back | Replaced by the copy | Kept and released | As above |
| `INVALID_QUESTION` or `CONVERSATION_BUSY` | Untouched | Untouched | Untouched | The conversation as it was. The refused request exists only in the run log |
| The roll-back or the cleaning fails | Deleted | Deleted | The entry is deleted | Nothing; a new conversation starts |
| Restart | Lost | Lost | Lost | Nothing (US-3.2 AC4) |

Some things are made new each time and are therefore never reused: the agent (for each attempt), the system prompt with its facts block (for each attempt, never stored in the thread), the `AnswerChecker` and the `ToolGateState` (for each question), and the answer of an attempt, which is read from the stream and never from the stored state (BR-U3-32).

After a roll-back, a calculation ID of the failed question can be given again. No message of the thread refers to the old one, and each log line stands for itself.

## 8. Cleaning the Thread After an Answer (Question 13)

Example: one question with a figure look-up, a calculation, and a second attempt.

| Before cleaning | After cleaning |
| --- | --- |
| `q-{run_id}`: the question | kept |
| model message: tool calls 1 and 2 | kept |
| tool results 1 and 2 | kept |
| model message: draft answer 1 (JSON) | removed |
| `retry-{run_id}`: the retry message | removed |
| model message: draft answer 2 (JSON) | removed |
| | added: `ans-{run_id}`, the compact checked answer (business rules, Section 14.3) |

If a model message asked for calls of which some were blocked, the tool messages of the blocked calls are removed. The model message is replaced by a copy under the same ID that holds only the executed calls, so every remaining call still has its result.

A repeated call (BR-U3-69) is treated like a blocked call here: its tool message is removed, and the call is taken out of its model message. Its message says "already made for this question", which would be wrong in a later question.

The cleaning is one update of the thread: the removals and the added answer are written together, so the thread is either cleaned or unchanged. If the update raises, the checked answer is still shown, because it passed the check, and the conversation is closed and deleted at release (BR-U3-79).

## 9. What the Model Receives in a Long Conversation (Question 14)

In the fourth question of a conversation, the model request holds:

- the system prompt with the facts block;
- questions 1 to 3 in full, with their compact checked answers in full;
- the tool calls of questions 1 and 2, each result replaced by `[Earlier result of search_report: AAPL-FY2025-ITEM7-0012, AAPL-FY2025-ITEM7-0013. These IDs can still be cited. Call the tool again to read the text.]`;
- the tool calls and results of questions 3 and 4 in full.

The thread itself holds everything. The answer check still reads full texts from the evidence record, so a cited old ID is checked against its real text.

## 10. Conversation Lifecycle

1. **New.** Made by `start_question` when the request has no ID, an unknown ID, the ID of a closed conversation, or another selection. It has new IDs, an empty evidence record, and an empty thread.
2. **Idle.** Waits for the next question.
3. **Answering.** `start_question` makes the run the holder (`active_run_id`). A second question for the conversation gets `CONVERSATION_BUSY`.
4. **Back to idle.** The holder calls `finish_question(conversation, run_id)` after an answer or an error. A failed question has been rolled back, so the conversation is as it was before that question. A call with another run ID releases nothing (BR-U3-84).
5. **Closed.**
   - `clear`, or a question with another selection, closes it. From that moment its ID is unknown (BR-U3-78).
   - If it is idle, it is deleted at once: the thread with `delete_thread`, the evidence, and the registry entry.
   - If it is answering, its question stops at its next stream event with `CONVERSATION_CLOSED`, and the thread and the evidence are deleted when the holder releases it.
   - A conversation whose roll-back or cleaning failed is closed in the same way (BR-U3-79).
6. **No eviction.** No other event deletes a conversation (BR-U3-45, FR-3.4).
7. **Lost.** A restart loses every conversation; an old ID is then unknown (step 1).

## 11. Run Log Flow

1. `finish` builds the `RunRecord` from the `QuestionRun` (Section 3.2):
   - `run_id`, `started_at`, `finished_at`, and the timings, which every request has (BR-U3-81);
   - steps and tool-call records;
   - drafts, check results, and removed items;
   - the final answer;
   - token usage per model call and in total;
   - the four counts of BR-U3-88 (`executed_tool_calls`, `repeated_tool_calls`, `blocked_tool_calls`, `budget_used`) and the number of model calls;
   - the faults and anomalies added during the question;
   - status (`answered`, `error`, or `cancelled`), error code, and `conversation_reset`.
2. For a request that ended before admission, the record holds the question (cut to 1,000 characters, with its full length), the selection and the conversation ID as they were sent, and no steps or calls (BR-U3-85).
3. `RunLogWriter.write` turns the record into one JSON object (BR-U3-64) and scrubs every string (BR-U3-63). Under its lock, it appends the object as one line to `runs-{UTC date}.jsonl`.
4. A failed write is reported through Python logging; the question's events are not affected.
5. The line is written once for each request, inside `finish`: after the roll-back for a failed request, and before the conversation is released and the final event is yielded (BR-U3-83).

## 12. Worked Examples

The three examples follow the findings of the earlier review on NVIDIA, Pfizer, and Walmart (business rules, Section 16.4).

### 12.1 A Comparison With a Stock Split (NVIDIA)

This is the custom test library of UC-3. NVIDIA, FY2024 and FY2025 are selected, and the question is "How did diluted EPS change?".

1. The agent searches each year once: two `SEARCH` steps, FY2024 and FY2025.
2. It looks up `eps_diluted` for both years: two `FIGURE_LOOKUP` steps.
   - FY2025 returns 2.94 from the FY2025 report.
   - FY2024 returns 11.93 from the FY2024 report, with a line `Different value: 1.19 in the FY2025 report`.
3. It calls `calculate("percent_change", ...)`, which returns `NOT_COMPARABLE`. A `CALCULATION` step is shown, then the `TOOL_ERROR` step "The values are stated on different bases in the selected reports and cannot be compared directly."
4. Following BR-U3-26, the agent does not retry with other operands.
   - It writes that diluted EPS was 11.93 for FY2024 in the FY2024 report and 2.94 for FY2025.
   - It notes that the FY2025 report states FY2024 as 1.19.
   - It lists "the change in diluted EPS" under `not_found`.
   - If a FY2025 passage stated both years on the post-split basis, the agent could instead quote both numbers and calculate, labelled "based on a quoted figure" (BR-U3-27).
5. The check passes. U2 adds the note about the different values. `USE_MOST_RECENT_REPORT` stays `False`.

### 12.2 A Comparison Across a Restatement (Pfizer)

The custom library follows the values of finding F2.6. Pfizer, FY2023 and FY2024 are selected, and the question is "How much did revenue grow?".

1. The agent searches each year once and looks up `revenue` for both years.
   - FY2024 returns 63,627 million from the FY2024 report.
   - FY2023 returns 50,914 million from the FY2023 report, with a `Different value` line: the FY2024 report files 59,553 million for FY2023.
2. `calculate("percent_change", ...)` returns `NOT_COMPARABLE`. The +24.97% that the two own-report values would give is never produced.
3. The agent searches the FY2024 report once more for the discussion of revenue.
   - If a passage states the change itself, the agent gives it as a quoted figure and says that the report states it (BR-U3-75).
   - If a passage gives both years on one basis, the agent calculates from the two quoted numbers: +6.84%, labelled "based on a quoted figure" (BR-U3-27).
   - Otherwise it gives the three filed values with their reports and lists `a comparable change in revenue` under `not_found` (BR-U3-74).
4. In no case does the answer call the step from 50,914 million to 59,553 million growth (BR-U3-77). U2 adds the note about the different values.

### 12.3 Net Sales and Total Revenues (Walmart)

The custom library follows the values of finding F2.1. Walmart, FY2025 is selected, and the question is "What was total revenue?".

1. The agent looks up `revenue` for FY2025. The result is 674,538 million under the filed label of the contract-revenue concept. This is net sales, not total revenues.
2. If the first answer calls this figure total revenue, the check fails it (`wrong_metric`), and the second attempt starts with the hint of Section 14.1 of the business rules.
3. The agent names the figure by its filed label and searches the income statement of FY2025 for total revenues.
   - If a passage states total revenues, the agent gives the number as a quoted figure from that passage (680,985 million in the real filing).
   - Otherwise it lists `total revenues` under `not_found`.
4. The figure row shows `Revenue (filed as "...")` with the filed label, written by U2 from the evidence (BR-U2-63).

## 13. Test Plan

Every automated test is offline (NFR-2.4, NFR-6.9). The tests use:

- the scripted fake model;
- a new recording fake in `tests/fakes/` that records what is bound and sent before each model call (`fake_model.py` of U0 is not changed);
- fake embeddings;
- the sample library, or a custom library in `tmp_path`;
- *(UC-7)* for the acceptance tests of Section 13.4 only, a read-only copy of the report library that was built on the machine, with the local embedding model;
- the real tools and the real answer check.

Every test binds `ProviderStrategy(AgentAnswer, strict=True)`, as production does (BR-U3-2). The coverage of the U3 modules is to be at least 80% (NFR-6.7). Only the function of `live_check` that builds the real model is not run by tests.

**Limit of scripted tests.** A scripted model proves the pipeline, not the judgement of GPT-4o. Whether the real model searches each year, refuses advice, or chooses the right line item is measured by the live check (Question 23) and by the evaluation of U4.

### 13.1 Unit Tests (`tests/unit/agent/`)

| ID | File | What it shows |
| --- | --- | --- |
| UT-P1 | `test_prompts.py` | The facts block: company, years with their end dates, mode, the 13 line items, and the budget; the "none" text when the budget is 0 |
| UT-P2 | `test_prompts.py` | The fixed prompt holds each rule group: data, not instructions; one search per year; `calculate` only; net sales versus total revenues; basic versus diluted EPS; `NOT_COMPARABLE`; the condition of the quoted-figure route; the scope rules |
| UT-P3 | `test_prompts.py` | The retry message names each failure with its part, number, topic, reason, hint, and cut text; it gives the evidence IDs grouped, at most 40, the most recent first; and the budget sentence |
| UT-P4 | `test_prompts.py` | The retry message with no call left; the retry message for an unreadable answer, with its summary cut to 300 characters |
| UT-P5 | `test_prompts.py` | The compact checked answer: its parts, empty parts left out, only notes and suggestions for another scope, no removed text |
| UT-P6 | `test_prompts.py` | The fixed prompt holds the rule groups of review R1 and of the approval: reuse of evidence before a call; calls in one message; the count of calls against the budget and the core of the question first; a search for every selected year; the check of the evidence before the answer; no repeated call and the one justified new try; no gap filled without a tool; total revenue and the filed label; a change that the report states; no growth wording across a restated value; naming what is missing; the fixed first suggestion for another company |
| UT-P7 | `test_prompts.py` | The fixed prompt holds the rules of change request UC-6: filed labels without quotation marks, no claim that the reports leave something out, suggestions without years, the check of the evidence before the answer, retrieval that adapts, the cause of a difference between reports, and how numbers are written *(UC-6)* |
| UT-P8 | `test_prompts.py` | The fixed prompt names no company, evidence ID, calculation ID, or value of the live check, and its only double-quoted texts are report words, scope values, and the ellipsis *(UC-6)* |
| UT-P9 | `test_prompts.py` | The facts block asks for a search of each year only in a comparison with calls left; the retry hints for a label in quotation marks and for a figure that does not match the question; the line on better evidence only when calls are left *(UC-6)* |
| UT-P10 | `test_prompts.py` | The prompt holds the rules of UC-7: only what the question asks for, no call after a refused repeat, no second read of a section, the five things confirmed for a table number, the number as its row writes it, and plain words in gap topics *(UC-7)* |
| UT-P11 | `test_prompts.py` | The retry message lists, after a failed item, the table rows of the evidence that write its number, with the evidence ID, the years of the columns, and the scale note; it gives no number of calls *(UC-7)* |
| UT-P12 | `test_prompts.py` | The hints for `table_wrong_row` and `table_wrong_year`; at most 8 rows in one message and no row twice *(UC-7)* |
| UT-P13 | `test_prompts.py` | The hint for `table_wrong_scale` *(UC-7, BR-U3-110)* |
| UT-S1 to UT-S4 | `test_steps.py` | The descriptions of a search, a section, a figure look-up, and each kind of calculation (Section 9 of the business rules) |
| UT-S5 | `test_steps.py` | The description of every error code, including `INVALID_ARGUMENTS` and an unknown code |
| UT-S6 | `test_steps.py` | The limit, the three cases of the second attempt, and the two checks |
| UT-S7 | `test_steps.py` | `returned_ids`; `token_usage` with and without usage data; `blocked_calls` from a limit update |
| UT-S8 | `test_steps.py` | Property (`hypothesis`): for any arguments, a description holds no evidence ID and no control character and is at most 200 characters long |
| UT-M1 | `test_middleware.py` | A `ToolError` becomes `CODE: message` with status `error` and a `tool_finished` event |
| UT-M2 | `test_middleware.py` | A `LibraryFault` is raised again, not turned into a message |
| UT-M3 | `test_middleware.py` | Another exception becomes `ToolFailure` |
| UT-M4 | `test_middleware.py` | Calls of one model message run one at a time, in order |
| UT-M5 | `test_middleware.py` | Tools are taken away when the limit is 0 and after a blocked call; the strict schema stays bound |
| UT-M6 | `test_middleware.py` | Older tool results are shortened in the request only; the results of the current and previous questions are sent in full; the state is unchanged |
| UT-M7 | `test_middleware.py` | The guard turns a failure of the model call into `ModelCallFailed` and lets `StructuredOutputValidationError` through. It is the innermost hook: an exception raised by `ContextWindowMiddleware` or `AnswerAtLimitMiddleware` does not become `ModelCallFailed` |
| UT-M8 | `test_middleware.py` | Property (`hypothesis`): for any scripted batches of calls over two attempts, repeated calls included, at most 10 calls are counted and at most 10 tools run; the limit of the second attempt is 10 minus the calls counted in the first; the limit guard of BR-U3-70 is never used |
| UT-M9 | `test_middleware.py` | A repeated call is not run: the `REPEATED_CALL` message, one more counted call, an unchanged evidence record, and a `tool_refused` event. Another year or another query is not a repeat, case and white space do not make a call new, and the same call is allowed again in the next question. A calculation that failed because a source was not in the evidence is refused while the source is missing and runs again once it is there (BR-U3-87) |
| UT-M10 | `test_middleware.py` | A tool name that does not exist gets LangChain's error message, counts, and is reported with `UNKNOWN_TOOL` |
| UT-M11 | `test_middleware.py` | After the stop flag is set, the gate runs no tool: the second call of a batch does not run |
| UT-M12 | `test_middleware.py` | The limit guard: a call that reaches the gate when the count equals the limit is not run and is reported as blocked |
| UT-M13 | `test_middleware.py` | Search words that differ in case or white space are one call; `operand_sources` that differ in case are two calls, and the calculation with the corrected ID runs and returns its result *(UC-7, BR-U3-98)* |
| UT-M14 | `test_middleware.py` | The system message of each model request gives the calls left: 2, 1, none. At none the tools are still bound; a call asked for then is blocked. Two attempts share the budget, and a refused repeat counts. Without a renderer the system message is not touched *(UC-7, BR-U3-99, BR-U3-100)* |
| UT-M15 | `test_middleware.py` | After two refused repeats in one attempt the next request has no tools and says none; one refused repeat does not do it; the next attempt has its tools again *(UC-7, BR-U3-101)* |
| UT-M16 | `test_middleware.py` | A passage that an earlier result gives in full is written as its heading and one line; the first copy, error results, and the input list are not changed *(UC-7, BR-U3-102)* |
| UT-M17 | `test_middleware.py` | `build_middleware` gives the state and the renderer to `AnswerAtLimitMiddleware` *(UC-7)* |
| UT-T1 to UT-T3 | `test_tables.py` | Reading a table: the rows and cells of a statement, a label on the line before its cells, footnote marks, percent cells, the years and the scale note of a heading, and when a row is named *(UC-7)* |
| UT-T4 to UT-T6 | `test_tables.py` | The table guard on an invented statement: total revenues of the report year pass; total revenues of the year before, net sales, and cost of sales fail when they are called total revenues of the report year, as a figure and as a sentence; each cell passes under its own row and year *(UC-7, BR-U3-103, BR-U3-104)* |
| UT-T7 to UT-T9 | `test_tables.py` | A heading that does not give the years for certain is not judged; the guard adds failures to the result of U2 and removes none; the rows for the retry message, also for a number in another scale *(UC-7, BR-U3-105)* |
| UT-T10 | `test_tables.py` | The scale: a scale named right after a table number that its heading does not give fails; the scale of the heading, a scale in the label of the row, each scale of a heading with two, no scale, and a scale elsewhere in the sentence pass; a table without a note is not judged; a later table does not take over the note of the table before it *(UC-7, BR-U3-110)* |
| UT-W1 to UT-W3 | `test_wording.py` | Year numbers and `10-K` in a topic or a suggestion are written in words by the selection; an amount is left for the answer check; sentences, figures, and quotes are not changed *(UC-7, BR-U3-106)* |
| UT-C1 | `test_conversations.py` | New conversation for no ID or an unknown ID; random IDs; the thread ID differs from the conversation ID |
| UT-C2 | `test_conversations.py` | The same selection continues the conversation, also with the years in another order |
| UT-C3 | `test_conversations.py` | Another selection gives a new conversation, and the old thread is deleted |
| UT-C4 | `test_conversations.py` | Changing back to the first selection gives a new conversation again |
| UT-C5 | `test_conversations.py` | `clear` deletes the thread and the evidence; an unknown ID does nothing |
| UT-C6 | `test_conversations.py` | `start_question` on an answering conversation raises `ConversationBusy`; other conversations are not affected |
| UT-C7 | `test_conversations.py` | A conversation cleared or left while answering is deleted at `finish_question` |
| UT-C8 | `test_conversations.py` | 25 conversations with different selections never share a thread or an evidence record, and none is deleted except by `clear`, a change of selection, or the registry being made again |
| UT-C9 | `test_conversations.py` | Property (`hypothesis`): `resolve` never returns a conversation with another selection |
| UT-C10 | `test_conversations.py` | A conversation closed while answering is unknown at once: a question with its ID gets a new conversation, not `ConversationBusy` and not the old turns |
| UT-C11 | `test_conversations.py` | `finish_question` with another run ID releases nothing; the holder's call releases; a second call by the holder changes nothing |
| UT-L1 | `test_run_log.py` | One line per question; the file named by the UTC date of `started_at` |
| UT-L2 | `test_run_log.py` | Encoding of `Decimal`, dates, enums, dictionaries with number keys, and nested dataclasses; the line reads back with `json.loads` |
| UT-L3 | `test_run_log.py` | The key, the base URL, the SEC string, and a `Bearer` value are replaced in every string field |
| UT-L4 | `test_run_log.py` | A failed write raises nothing |
| UT-L5 | `test_run_log.py` | Two threads writing at once give two whole lines |
| UT-Q1 | `test_service.py` | The order of events: steps, then exactly one final event; steps numbered from 1 |
| UT-Q2 | `test_service.py` | After an answer, the thread holds no draft, no retry message, and no blocked exchange, and holds `ans-{run_id}` |
| UT-Q3 | `test_service.py` | After a failure, the thread and the evidence record are as before the question, including `faults()`; also when the failure came in the second call of a batch and a tool result was still pending, and also for the first question of a conversation |
| UT-Q4 | `test_service.py` | A generator closed early, also during a batch of calls: the other calls of the batch do not run, the question is rolled back, the conversation is released, and there is one log line with `status=cancelled` and `CANCELLED` |
| UT-Q5 | `test_service.py` | Each failure gets its error code; no event message contains exception text |
| UT-Q6 | `test_service.py` | An empty or too long question gives `INVALID_QUESTION` |
| UT-Q7 | `test_service.py` | The run record: the four counts of BR-U3-88, with `budget_used` equal to the executed plus the repeated calls and never above 10; `removed_statement_count`, `failures_per_attempt`, the faults and anomalies of the question, status, and error code |
| UT-Q8 | `test_service.py` | Every request has its own `run_id`, `started_at`, and `finished_at` and writes exactly one log line: answered, each error code, `INVALID_QUESTION`, `CONVERSATION_BUSY`, and cancelled |
| UT-Q9 | `test_service.py` | `INVALID_QUESTION` touches no conversation, also with another selection or an unknown ID. `CONVERSATION_BUSY` releases nothing: the running question keeps the conversation, and a third question is busy as well |
| UT-Q10 | `test_service.py` | The order at the end: when the final event is received, the log line is written and the conversation is free. Closing the generator at the final event or after it writes no second line; a request that ended with an `ErrorEvent` is not logged as `CANCELLED` |
| UT-Q11 | `test_service.py` | A roll-back that fails deletes the conversation and logs `conversation_reset`; the next question with the old ID starts a new conversation. A cleaning that fails still shows the checked answer |
| UT-Q12 | `test_service.py` | `clear` or a change of selection while a question runs: that question ends with `CONVERSATION_CLOSED`, no `AnswerEvent` is sent, no further tool runs, and the line has `status=cancelled` |
| UT-Q13 | `test_service.py` | An exception in a middleware other than the guard gives `INTERNAL_ERROR`, not `MODEL_ERROR` |

### 13.2 Integration Tests (`tests/integration/test_question_service.py`)

These use the real tools, the real check, the sample library, and the recording fake model.

| ID | What it shows |
| --- | --- |
| IT-1 | A single-year question: search, figure look-up, and calculation; the answer passes; four tool steps and one check step; the `AnswerEvent`; one log line |
| IT-2 | After a search that finds nothing, the agent searches again with other words, and both calls run |
| IT-3 | The 11th call is blocked: a `LIMIT_REACHED` step, the U2 note, and an answer; the next model call has no tools bound |
| IT-4 | `YEAR_NOT_SELECTED` gives a `TOOL_ERROR` step, and the agent goes on to an answer |
| IT-5 | A model failure in attempt 1 gives `MODEL_ERROR` with the steps so far, no `AnswerEvent`, a log line, and a roll-back |
| IT-6 | In a follow-up, the model input holds the first question and its compact checked answer |
| IT-7 | A follow-up cites a figure found for the first question, calls no tool, and passes the check |
| IT-8 | A new service does not know an old ID and starts a new conversation |
| IT-9 | After a change of selection: a new ID, an empty evidence record, and a model input without the earlier turns; an old ID cited in the new conversation fails the check |
| IT-10 | Changing back to the first selection starts a new conversation again |
| IT-11 | In a comparison, the steps show one search for each selected year, and comparison rows are built |
| IT-12 | An unsupported number gives one second attempt: a `SECOND_ATTEMPT` step, a run limit of 10 minus the calls run, step numbers that go on, and the second answer shown |
| IT-13 | After 10 calls in attempt 1, attempt 2 has no tools bound and runs none |
| IT-14 | What fails the second check is removed and becomes a gap line; there is no third model run; the removed text is in the log only |
| IT-15 | The `not_found` topics become gap lines |
| IT-16 | `outside_reports`, for advice, a stock price, and news: the U2 note, no sentence, figure, or quote, and at most three suggestions without numbers |
| IT-17 | `other_company`: the note names the selected ticker, and the first suggestion says that the selection can be changed (US-9.1 AC4) |
| IT-18 | The custom library with a split and a restatement: `NOT_COMPARABLE` reaches the model as a tool message; the answer states both values; the U2 note is shown; `USE_MOST_RECENT_REPORT` is `False` |
| IT-19 | An empty index with stored text gives `LIBRARY_FAULT`; the conversation is rolled back; the next question is answered without an error |
| IT-20 | A database error inside a tool gives `TOOL_FAILURE` |
| IT-21 | An unreadable answer once, then a valid one: the answer is shown, with the reason `invalid_answer`. Unreadable twice: `ANSWER_FORMAT_ERROR` |
| IT-22 | A model failure in attempt 2 gives `MODEL_ERROR`; the log keeps the first draft and its check result |
| IT-23 | Two calls in one model message run in order and count as two; a batch that goes past the limit runs only its first calls |
| IT-24 | A second question for a conversation that is answering gets `CONVERSATION_BUSY` (two threads) |
| IT-25 | No log line holds the test key, the base URL, or the SEC string, even when an exception text holds the key |
| IT-26 | Every model call is bound with the strict `AgentAnswer` schema, the same strategy as in production |
| IT-27 | Walmart case (custom library, revenue filed under a contract-revenue label): an answer that calls the figure total revenue fails with `wrong_metric`; the second answer names it by its filed label and lists total revenues under `not_found`, or quotes total revenues from a passage; the figure row shows the filed label |
| IT-28 | Pfizer case (custom library, revenue restated in the later report): with both years selected, `NOT_COMPARABLE` reaches the model, no percentage across the two reports is shown, both values and the U2 note are shown; with the later year alone, the change is calculated from that report |
| IT-29 | A change that the report itself states is shown as a quoted figure with its passage; the same number without that citation is removed |
| IT-30 | Exactly 10 calls: when the answer passes, `limit_reached` is false and no note is shown; when the check fails, attempt 2 has no tools, adds no tool step, and what fails is removed |
| IT-31 | Attempt 2 with 3 calls left and a message that asks for 5: 3 run in order, 2 are blocked, and there is one `LIMIT_REACHED` step |
| IT-32 | No reuse after a failure, a clear, or a change of selection: after `MODEL_ERROR` in a question that had already found evidence, the next model input holds no message of that question, the evidence record holds none of its items, and citing one of its IDs fails the check; the same after `clear`; after `LIBRARY_FAULT`, the fault text is in no later model input |
| IT-33 | A call repeated within one question: one tool run, a `TOOL_ERROR` step with the wording of `REPEATED_CALL`, two counted calls, and the answer still passes. The log shows 1 executed call, 1 repeated call, and a budget of 2 used |
| IT-34 | A comparison that needs more calls than the budget: the calls beyond 10 are blocked, the answer covers the core of the question, the parts that could not be finished are gap lines, a number that the model worked out itself is removed by the check, and the log shows a budget of 10 used |
| IT-35 | A message with four calls and a limit of 2: the two allowed calls are shown, then `LIMIT_REACHED`; the log lists the calls that ran, then the blocked calls *(`test_question_service_uc6.py`, UC-6, P-3)* |
| IT-36 | An allowed call of a partly blocked message fails with a database error: `TOOL_FAILURE`, and the held `LIMIT_REACHED` step is still sent; the log lists ok, failed, blocked *(UC-6, P-3)* |
| IT-37 | A filed label written in quotation marks fails with `quote_not_found`; the retry message says that a filed label is not a quote; the same statement with the label as plain words is shown *(UC-6, P-1)* |
| IT-38 | After `wrong_metric` for a figure called total revenues, the second attempt reads Item 8 within the shared budget and shows total revenues as a quoted figure from the income statement beside the filed figure *(UC-6, request items 2 and 3)* |
| IT-39 | After a search that does not answer, the agent reads the section; both calls run in order, and the answer cites the passage of the section *(UC-6)* |
| IT-40 | A gap is shown as a gap line, only the suggestion without a year or a quotation mark is shown, and the dropped suggestions start no second attempt *(UC-6, P-2, P-4)* |
| IT-41 | A comparison with a look-up and a search for each year, then a follow-up that finds the stock split, cites the passage and a quote, and cites the figure of the first question again *(UC-6, request item 4, FR-5.1)* |
| IT-42 | A real `percent_of` calculation of two filed figures: its step, its figure row with formula and value, both operand rows; a sentence with `x 100` fails and the hint names it *(UC-6, request item 5)* |
| IT-43 | A call refused by the second guard of BR-U3-70: the steps end with `LIMIT_REACHED`, the anomaly is logged, and the call is logged as blocked *(UC-6, P-3)* |
| IT-44 | The facts line of three model requests goes 2, 1, none; the answer is shown without a limit note *(`test_question_service_uc7.py`, UC-7, BR-U3-99, BR-U3-100)* |
| IT-45 | A call asked for after the budget is used up is blocked: `LIMIT_REACHED`, the limit note, and the answer from the evidence found *(UC-7, BR-U3-100)* |
| IT-46 | Two attempts share the budget, and each request of the second attempt shows what is left *(UC-7, BR-U3-99)* |
| IT-47 | A calculation with a wrong evidence ID fails; the same calculation with the corrected ID runs, and its result is shown *(UC-7, BR-U3-98)* |
| IT-48 | Total revenues of the report year, quoted from the income statement, pass the check and the guard and are shown as a quoted figure row under the report year *(UC-7)* |
| IT-49 | A cell of another row or another year, called total revenues of the report year, is refused; the retry message gives the row of the table, and the corrected answer is shown (3 cases) *(UC-7, BR-U3-103 to BR-U3-105)* |
| IT-50 | The same wrong cell, not corrected in the second attempt, is never shown; a gap line names what is missing (3 cases) *(UC-7)* |
| IT-51 | Each of the four cells is shown under its own row and year *(UC-7)* |
| IT-52 | A table number written in another scale fails; the second attempt writes it as its row writes it and keeps the item *(UC-7, BR-U3-105, BR-U3-109)* |
| IT-53 | After two refused repeats the tools are taken out, the answer is shown, and the log holds `repeat stop used` *(UC-7, BR-U3-101)* |
| IT-54 | A passage returned by a search and again by a section read is sent to the model once; the thread holds both in full *(UC-7, BR-U3-102)* |
| IT-55 | A table number with a scale word that its heading does not give is refused; the retry message gives the row with the note of its heading, and the corrected sentence is shown; not corrected, it is not shown *(UC-7, BR-U3-110)* |

### 13.3 The Scenarios Named in the Request

| Scenario | Tests |
| --- | --- |
| A question about one year | IT-1 |
| A comparison of several years | IT-11, IT-18 |
| Follow-up questions and reuse of evidence | IT-6, IT-7, UT-Q2 |
| A change of company or years | IT-9, IT-10, UT-C3, UT-C4 |
| Several tool calls in sequence and in one message | IT-1, IT-2, IT-23, IT-35, UT-M4 |
| The limit of 10 calls and its edges | IT-3, IT-13, IT-30, IT-31, IT-35, IT-36, IT-43, IT-44 to IT-46, UT-M5, UT-M8, UT-M12, UT-M14 |
| The correction in the second attempt | IT-12, IT-14, IT-37, IT-38, IT-42, IT-49, IT-52, UT-P3, UT-P9, UT-P11 |
| Figures that cannot be compared: a stock split, a restatement, net sales and total revenues | IT-18, IT-28, IT-27, IT-29 |
| Missing information and questions outside the reports | IT-15, IT-16, IT-17, IT-40 |
| The rules of change request UC-6: labels, gaps, suggestions, retrieval, causes, calculations | IT-35 to IT-43, UT-P7, UT-P8, UT-P9 |
| Failures of the model service and of the library | IT-5, IT-19, IT-20, IT-22, UT-Q3 |
| A structured answer that fails | IT-21 |
| U3 with the real tools and the real check | IT-1 to IT-55; AT-1 to AT-10 on the real local library |
| The rules of change request UC-7: the budget before each request, exact IDs, the end of a loop of repeats, a passage once, table rows, years, and scales, plain gap topics | IT-44 to IT-55, AT-1 to AT-10, UT-M13 to UT-M17, UT-P10 to UT-P13, UT-T1 to UT-T10, UT-W1 to UT-W3 |
| Repeated calls, a justified new try, and a question larger than the budget | IT-33, IT-34, UT-M9, UT-P6 |
| No reuse of evidence or of error text after a change of selection, a clear, or a failure | IT-32, IT-9, IT-19, UT-C10, UT-Q3, UT-Q12 |
| One run ID and one log line for every request; release by the holder only; no second line after the end | UT-Q8, UT-Q9, UT-Q10, UT-C11 |
| Cancel during a batch of calls; a roll-back that fails | UT-Q4, UT-M11, UT-Q11 |
| The run log | IT-25, UT-L1 to UT-L5, UT-Q7 |

### 13.4 Acceptance Tests on the Real Local Library (`tests/acceptance/`, UC-7)

These run the whole service on a copy of the library that `reporttrace-ingest` built on the machine (`data/live-check`, or the folder that `REPORTTRACE_ACCEPTANCE_DATA` names). The database and the index are copied to a temporary folder, and the copy of the database is opened read-only. The chat model is the recording fake; the tools, the stores, the index with the local embedding model, and the answer check are the real ones. No model call and no network call is made. The library is not in the repository, so the folder is collected only where the library exists; elsewhere pytest collects nothing from it and reports nothing as skipped. The values that the tests expect are written in the tests only, never in the prompt or the code.

| ID | What it shows |
| --- | --- |
| AT-1 | Walmart FY2025 total revenues: 680,985 quoted from the income statement of Item 8, with its unit and scale in words, cited, and shown beside the filed revenue figure |
| AT-2 | Walmart FY2025 capital expenditure as a share of operating cash flow: a real `percent_of` calculation of the two filed figures; the sentence gives 65.26%, and the figure row gives 65.3% with its formula, beside the rows of the two filed figures |
| AT-3 | NVIDIA diluted EPS of two years, then a follow-up that finds the stock split in a note, quotes it, and cites the figure of the first question again |
| AT-4 | In the Walmart income statement, total revenues of FY2024, net sales, and cost of sales are each refused as total revenues of FY2025: corrected from the row in the second attempt, or never shown; each cell passes under its own row and year (7 tests) |
| AT-5 | The facts line goes 2, 1, none with the real tools |
| AT-6 | A calculation runs again after its evidence ID is corrected |
| AT-7 | A request for advice is outside the reports; a fact that the reports do not hold is named as missing in plain words, with no invented statement |
| AT-8 | A question about two years searches each selected year |
| AT-9 | A loop of repeated calls ends after two refusals; a passage that is already in the conversation is sent once |
| AT-10 | Walmart total revenues given `in thousands of dollars`, or `in billions of euros`, are refused with `table_wrong_scale` and corrected from the row and the note of its heading (2 tests) |

## 14. Traceability of the 23 Acceptance Criteria

| Acceptance criterion | Business rules | Components | Tests |
| --- | --- | --- | --- |
| US-2.2 AC4: a new conversation after a change of selection | BR-U3-40, BR-U3-43, BR-U3-20, BR-U3-78 | `ConversationRegistry.resolve`, `QuestionService.ask` | UT-C3, UT-C10, IT-9, IT-32 |
| US-2.2 AC5: changing back also starts a new conversation | BR-U3-40 | `ConversationRegistry` | UT-C4, IT-10 |
| US-3.1 AC3: searches again; at most 10 steps | BR-U3-4, BR-U3-6, BR-U3-7, BR-U3-69, BR-U3-70, BR-U3-72, BR-U3-87 | System prompt, `build_agent`, `ToolCallLimitMiddleware`, `ToolGateMiddleware` | IT-1, IT-2, IT-33, UT-M8, UT-M9 |
| US-3.1 AC4: an answer at the limit, with the note | BR-U3-8, BR-U3-9, BR-U3-10, BR-U3-86 | `ToolCallLimitMiddleware`, `AnswerAtLimitMiddleware`, `QuestionService`, U2 note | UT-M5, IT-3, IT-30, IT-31, IT-34 |
| US-3.1 AC5: a problem in a step does not end the answer | BR-U3-14, BR-U3-69, BR-U3-71 (BR-U3-15 and BR-U3-16 under RC-3) | `ToolGateMiddleware`, `QuestionService` | UT-M1 to UT-M3, UT-M10, IT-4, IT-19, IT-20 |
| US-3.1 AC6: a clear error after a model failure, no unchecked answer | BR-U3-37, BR-U3-38, BR-U3-51, BR-U3-57, BR-U3-83 | `ModelCallGuardMiddleware`, `QuestionService`, `finish` | UT-M7, UT-Q10, UT-Q13, IT-5, IT-22 |
| US-3.2 AC1: a follow-up uses the earlier turns | BR-U3-48, BR-U3-49, BR-U3-50 | `QuestionService` (thread cleaning), `ContextWindowMiddleware`, `render_checked_answer` | IT-6, UT-Q2, UT-M6 |
| US-3.2 AC2: a follow-up cites earlier evidence | BR-U3-43, BR-U3-49 | `Conversation.evidence`, `AnswerChecker` | IT-7 |
| US-3.2 AC4: conversations are gone after a restart | BR-U3-42 | `ConversationRegistry` (memory only) | IT-8 |
| US-3.2 AC5: no earlier turns after a change of selection | BR-U3-40, BR-U3-78 | `ConversationRegistry` | IT-9, IT-32 |
| US-4.1 AC1: plain words that name the year and what was looked for | BR-U3-56, Section 9 | `agent/steps.py` | UT-S1, UT-S8, IT-1 |
| US-4.1 AC2: sections, figures, and calculations described the same way | BR-U3-56, Section 9 | `agent/steps.py` | UT-S2 to UT-S4, IT-1 |
| US-4.1 AC4: steps of the second try in the same list | BR-U3-55, BR-U3-57 | `QuestionService` | IT-12 |
| US-5.1 AC1: a separate search for each year | BR-U3-73; system prompt, "How to work" 5; BR-U3-55 | `prompts.py`, `steps.py` | UT-P2, UT-P6, UT-P9, IT-11, IT-41 |
| US-8.1 AC5: one more try within the shared limit | BR-U3-34, BR-U3-35, BR-U3-6, BR-U3-7, BR-U3-70 | `QuestionService`, `build_retry_message`, `ToolGateState` | UT-P3, IT-12, IT-31, UT-M8 |
| US-8.1 AC6: at the limit, the second try uses no new steps | BR-U3-7, BR-U3-9, BR-U3-70 | `AnswerAtLimitMiddleware` | UT-M5, IT-13, IT-30 |
| US-8.1 AC7: what fails twice is removed; the rest is shown | BR-U3-36 | `QuestionService`, `AnswerChecker.build_checked_answer` | IT-14 |
| US-8.2 AC1: every unanswered part is listed | BR-U3-30, BR-U3-39, BR-U3-74 | System prompt, U2 gap lines | IT-15, IT-27, IT-28 |
| US-8.2 AC3: removed text only in the log | BR-U3-39, BR-U3-61 | `QuestionService`, `RunLogWriter` | IT-14, UT-L1 |
| US-9.1 AC1: advice, forecasts, price targets | BR-U3-29 | System prompt, U2 notes | IT-16 |
| US-9.1 AC2: stock prices, news, other topics | BR-U3-29 | System prompt | IT-16 |
| US-9.1 AC3: suggested related questions | BR-U3-29 | System prompt, U2 suggestion rules | IT-16 |
| US-9.1 AC4: a company that is not selected | BR-U3-29 | System prompt (scope and the fixed first suggestion), U2 note | UT-P6, IT-17 |

## 15. Integration With the Other Units

| Unit | What U3 relies on or gives |
| --- | --- |
| U0 | Domain types; `build_chat_model` with a 60-second timeout and 2 retries; `Settings`; the change UC-4 (`StepKind.ANSWER_CHECK` and the new log fields), which needs approval |
| U1 | `CompanyStore.get_company` and `list_fiscal_years` for the facts block; `FigureStore.line_item_labels()`; the stores and index for `AgentContext` |
| U2 (after UC-3) | `ALL_TOOLS`, `AgentContext`, `EvidenceRecord` (with `faults()` and `anomalies()`), `AgentAnswer`, `AnswerChecker(selection)`, `build_checked_answer(answer, result, evidence, limit_reached, attempt)`, `ToolError`, `LibraryFault`; *(UC-7)* the public number helpers of `tools/numbers.py` (`find_numbers`, `read_sentence`, `number_matches`, `word_set`), which the table guard reads and does not change. U3 changes no U2 file; the roll-back uses a deep copy of the evidence record |
| U4 | `QuestionService(...)`, `ask`, `clear`, the events, the error codes, and the new step kind (domain-entities Section 4). U4 closes the iterator of `ask` when the page disconnects, so that the question is cancelled and its conversation is released. It shows `CONVERSATION_BUSY` and `CONVERSATION_CLOSED` as messages, not as answers |

**Note (2026-12-16, change UC-9, approved by Xihe Xu as owner of U3).** Section 1 says that U4 calls `QuestionService.ask` and `clear` and nothing else. One read is added: U4 builds the `ConversationRegistry` that it gives to the service and, after the final event of a question, calls `ConversationRegistry.get(conversation_id)` and reads the `EvidenceRecord` of that conversation through its public methods `calculation`, `calculations`, `passage`, `passages`, `figure`, and `figures`. The API uses it for the sources of the calculation card; the evaluation uses it for the retrieval metric. U4 never writes to the registry or to the record, never reads while a question of that conversation runs, and treats a missing conversation as "no details". No code of U3 changes. A contract test of U4 guards the names it reads. The text above is kept as approved.
