# SequelAgent 2: conversations, feedback and adoption

## Problem
A single question rarely finishes the job. People narrow a result ("only outlet stores"), and the owner of an AI analyst has to
know whether people use it, whether the answers help, and what it cannot answer yet.

## Users
| Who | Needs |
|---|---|
| Merchant or planner | Ask, then follow up without repeating the whole question; say when an answer is wrong |
| Product owner | See usage, answer rate, helpfulness, speed, model use and the list of questions that need work |

## What is in scope
1. **Follow-up questions.** The last 4 answered turns go to the model with the new question. The answer states how the follow-up
   was understood. Every query passes the same safety checks as a first question.
2. **Feedback.** Helpful or not; when not, a reason from a fixed list and an optional comment.
3. **Usage log.** One local SQLite file. Email addresses and long numbers are removed before anything is written.
4. **Adoption page.** The measures below, with a CSV export. Sample data is generated for demonstration and always labelled.

## Out of scope
Login and per-user permissions, alerting, a hosted database, and follow-ups that need results from earlier answers
(the model sees earlier questions and queries, never result rows).

## Measures
| Measure | Definition |
|---|---|
| Questions | Every question the model replied to |
| Answer rate | Answered ÷ questions |
| Safely stopped | Refused by the model or blocked by a check |
| Follow-up share | Follow-up questions ÷ questions |
| Sessions | Distinct conversations that asked something |
| Helpful rate | Rated helpful ÷ rated (shown with the number rated) |
| Typical time | Median seconds per question |
| Estimated cost | Tokens × the prices you configure; not shown until prices are set |
| Needs attention | Questions that failed, were refused or blocked, or were rated not helpful |

## Done when
- A follow-up keeps the earlier filters unless the new question changes them, scored on a set of multi-turn test cases.
- An unsafe follow-up is refused or blocked.
- A failure to write the log never stops an answer.
- No email address or phone number typed into a question reaches the log.
- Unit tests, the scorecard replay, the dependency audit and the code scan pass.
