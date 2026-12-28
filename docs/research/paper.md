# Governed natural language reporting in microfinance
## A software case study of BURO Bangladesh
### Abstract
A branch manager asking for an employee count can change the wording without changing the intended report. Adding a branch code, however, can change which records belong in the answer. A reporting assistant must distinguish those two kinds of change. This study examines how the BURO Bangladesh application selects human resources reports and assigns access to them. It combines inspection of a fixed software revision with paired tests of its deterministic question router and synthetic tests of its administration dashboard.
The optional catalog raised operation matches from 16 to 43 on 43 supplied English prompts. Adding the word “Please” reduced matches to 16. A longer polite introduction reduced them to zero. In a separate experiment, a narrowly defined retry recovered the complete original plan for all 43 questions under both introductions. The same retry returned no plan for any of the 86 variants carrying an additional branch clause. Five isolated dashboard tests passed, including rollback after a simulated audit failure.
These results establish a reproducible difference between coverage of approved examples and tolerance of ordinary phrasing. They concern report selection and policy administration. Whether a particular employee receives the right figures from Oracle remains an independent question for deployment evaluation.
### 1   Introduction
An auditor, a branch manager and a national manager can ask the same question and legitimately expect different totals. The employee asking may have permission to use the reporting tool yet lack permission to inspect a named employee. Even a correct choice of report can produce an unacceptable answer if the system loses a geographical qualifier or aggregates before applying scope.
This case study follows one request from business vocabulary to a reviewed operation, then examines the separate decision about who can use that operation. Its contribution is a paired test that treats changes in politeness and changes in scope differently. The same procedure can be repeated when a report designer adds a new template.
**Keywords** Microfinance, report routing, access control, semantic models, Bangla, enterprise AI
---
## 2   Research context and questions
### From database questions to business operations
Spider and BIRD evaluate the mapping of natural language to database queries across diverse schemas [1, 2]. Each provides a useful frame for semantic correctness. In the BURO application, the unit selected by the HR router is smaller. A report name refers to a reviewed business operation. Its parameters describe what the caller requests. The approved view and adapter determine how to retrieve it. Consequently, selecting the right name is necessary but insufficient for a correct answer.
Research on tool use describes how language models can alternate reasoning and actions [3]. The surrounding application offers model-assisted tool selection. This study isolates the deterministic route because its output can be compared exactly across runs. None of the reported percentages measure a language model. Retrieval-augmented generation [4] could help locate relevant definitions, but retrieving the definition of a report cannot authorize its execution.
### Organizational policy and prior systems
Role-based access control associates permissions with organizational roles [5]. Attribute-based access control can evaluate properties of the subject, resource, action and environment at decision time [6]. BURO combines group membership with explicit user selections. An administrator may use division, department or designation to generate those selections from a roster. This is a snapshot. A later change of employment requires reconciliation before the original selection can be trusted.
Three external systems inform the comparison. OpenAI describes organizational context in its internal data agent [7]. OpenSAFELY documents controlled analysis of sensitive health records in England [8]. Microsoft describes filtering rows in semantic models and the limits of that protection across workspace roles [9]. These examples motivate separate checks for meaning, authority and returned data. They provide no performance baseline for BURO.
### Research questions
**RQ1** How many of the supplied questions map to their expected operation with and without the optional catalog?
**RQ2** Which wording changes preserve the full plan, and can a narrow retry recover polite requests while retaining a branch qualifier?
**RQ3** What evidence do the dashboard tests provide about the transition from an approved roster to effective tool selections?
---
## 3   From a question to a permitted report
### Case boundary
The artifact is the Django application at revision ca82976 of the private BURO project [10]. The reviewed code includes a Model Context Protocol (MCP) gateway, an HR adapter, semantic models and an access dashboard. The release script builds container images and deploys to Kubernetes. Repository contents establish that these components exist. They cannot establish which options an operator has enabled on a running cluster.
|Decision|Evidence in the application|What still needs checking|
|Interpret|The HR grammar and templates return a plan.|Did the plan preserve every filter?|
|Authorize|The gateway checks tools and the adapter accepts an operation allowlist.|Does this person have this operation now?|
|Retrieve|Adapter SQL uses reviewed views and bound inputs.|Are rows scoped before aggregation?|
|Present|Report code orders and limits rows for ranked requests.|Does the visible result match the approved total?|
**Table 1.** Four decisions for one request. Each has a different failure condition. The table describes responsibilities rather than a fixed execution sequence.
### Why the report name alone is insufficient
“Top 10 branches by employee count” and “Employee count by branch” share the same operation in the supplied fixtures. The first requires descending order and a limit of ten. A test comparing only operation names would miss a dropped limit. The paired evaluation therefore also compares complete plan dictionaries, including any order, category, limit and filters.
### A deployment example
The supplied Oracle view DOC_DISCIPLINARY_RECORD contains both a current branch and a recorded branch. A transfer between branches can change counts by current assignment without changing the history of disciplinary letters. A report owner must specify the intended branch, whether to count letters or distinct people, and which date defines the interval. The view description alone cannot settle those choices. No disciplinary rows were read. A NiFi export of Oracle dictionary metadata could suggest fields for review. This proposed workflow was outside the experiment.
---
## 4   Evaluation protocol
### Design and material
Following the artifact evaluation approach of Peffers et al. [11], the study evaluates a working implementation under controlled changes. The unit is a pair consisting of a supplied question and a transformed version. The repository contains 43 English questions with 39 distinct target operations. Some targets recur. These examples form a regression suite written for the application, so reporting a population accuracy estimate would be inappropriate.
The evaluation starts a clean Python process for each configuration. The first removes HR_REPORT_CATALOG from the environment. The second points it at the supplied catalog of 27 additional operations. Both use the same requested_plan function. Three legacy dimensions map to the corresponding total, gender and employment status operations. The evaluator treats an empty plan or a ValueError as no plan and lets unexpected exceptions stop the run.
### Paired transformations
**Spacing.** Triple the spaces between words and add two spaces at each end. The expected operation and all plan values should remain unchanged.
**Politeness.** Prepend “Please ” or “Could you please ” to each original question. The prefix carries no additional reporting constraint. The experiment preserves the rest of each string, including its capitalization.
**Scope.** Remove terminal English sentence punctuation and append “ for branch 0253”. This is a stress test for unconsumed text. Some inputs already include a location or another constraint. A refusal is preferable to silently dropping the added clause. No claim is made that every resulting sentence is natural or executable.
### Outcomes and follow-up experiment
For each set, the operation match rate is the number of expected operation names returned divided by 43. A second measure counts nonempty plans exactly equal to the original plan. After examining failures, the study added a retry in the evaluation script only. If the first attempt produced no plan, the retry removed one of the two leading polite phrases once and called the same router again. Both qualified and unqualified inputs were tested. This exploratory remedy used the same prompts that revealed the problem.
---
## 5   Results
### Catalog coverage and phrasing
|Input condition|Default hits|Extended hits|Extended no plan|
|Original wording|16 / 43|43 / 43|0|
|Repeated spaces|16 / 43|43 / 43|0|
|Please|16 / 43|16 / 43|27|
|Could you please|0 / 43|0 / 43|43|
|Added branch clause|0 / 43|0 / 43|43|
**Table 2.** Hits count matches to the original operation. For the branch stress test, a hit would require inspection of the added filter. No other operation was returned in any cell. These 430 calls represent repeated conditions on the same 43 questions.
**RQ1.** The extended catalog matched 27 more original questions, increasing fixture coverage from 37.2% to 100%. Catalog expansion supplied the operations targeted by these questions. The size of the gain therefore depends on how the suite was constructed.
**RQ2.** Repeated spaces preserved every available plan. A single polite word removed the entire observed coverage gain. Inspection of hr_intent.py explains the asymmetry. The router attempts catalog matching before stripping an optional “please” for the remaining grammar. The catalog matcher normalizes spaces and punctuation and matches the whole question. The remaining grammar also lacks the longer introduction.
### What the retry recovered
In extended mode, the experimental retry reproduced all 43 original plans for each polite prefix. In default mode, it recovered only the 16 plans available to begin with. Neither configuration produced a plan for the 86 prefixed branch variants. A missing plan here says nothing about what the gateway might subsequently do with an unresolved question.
### Language and adapter checks
Three English and Bangla pairs covering total headcount, gender and employment status produced identical plans within each pair in both modes. The wording came from supported patterns. The separate repository catalog test passed 43 routing and input checks and exercised 27 mocked Oracle operations. It reuses the fixtures in Table 2, so it provides a consistency check rather than independent replication.
---
## 6   Access administration and implications
### What the dashboard tests establish
**RQ3.** Five tests passed using synthetic accounts in an isolated Django application. The tests exercised the project’s board, permission logic and database models. An in-memory SQLite database, a minimal URL configuration and a substitute configuration provider isolated these components from the deployment.
|Test|Observed behavior|
|Dashboard requests|An ordinary account received HTTP 403 for GET and POST. A superuser could open the board.|
|Preview and application|Preview left selections unchanged. Applying the batch assigned the tool and branch, logged an event and invalidated a stale preview.|
|Conflicting selectors|The importer rejected a person matching two rules.|
|Audit failure|A simulated logging exception rolled back the new tool selection.|
|CSV grant and removal|After two uploads, the user had an empty tool selection and loan scope NONE.|
**Table 3.** The assertions concern local state and tool eligibility. No live report was delivered during these tests.
### A transfer between departments
Consider an auditor who moves to branch operations. The import uses the supplied roster to assign explicit tools. Those assignments take precedence over group-derived selections. Omitting the transferred employee from a later file leaves the old assignment in place. In the reviewed implementation, an empty explicit tool list blocks access through the selection check. Deleting that policy instead returns the user to group evaluation. These two administrative actions have different consequences.
A practical control is to reconcile transfers and departures against active grants and require a recorded decision on each mismatch. The organization should test the result through a report endpoint with an authorized branch and a second, excluded branch. A dashboard that displays branch codes cannot demonstrate that every upstream service filtered the corresponding records. The branch field in this importer applies to tools configured for User Access scope. Other services retain their own controls.
---
## 7   Discussion and conclusion
### Engineering implications
The contrast between “Please” and “for branch 0253” suggests a useful acceptance test for future changes. A release should preserve the full plan when a courtesy phrase is added. For a new geographical qualifier, it should either represent the qualifier explicitly and verify permission or request clarification. The observed retry gives developers a small candidate change to evaluate. It has not been added to the production router. Any implementation should also test negation, dates, quoted names and mixed Bangla and English requests.
The cost of losing a branch constraint differs from the cost of asking a user to rephrase. A future evaluation should report omitted constraints, unexpected grants, unnecessary refusals and correct answers separately. Combining them into one accuracy number would obscure which errors could expose sensitive information.
### Limits and field evaluation
The sample came from existing templates and contains few independent language variations. The comparison does not isolate every difference between default and extended behavior. It measures neither Oracle results nor full agent responses. The local tests exclude live directory changes, concurrent administrators, scheduled delivery, caches and downstream exports. On-premises hosting alone provides no assurance about where a model provider processes a request.
A field study could start with 250 independently written tasks, each expressed in English and Bangla. Report owners should specify the authorized scope, expected filters and reference result before testing. Reserve whole task families for evaluation to reduce overlap with template development. Compare manual reporting and the assistant under identical permissions using synthetic data first. Record answer agreement, unauthorized disclosures, clarification rates and median and 95th percentile completion times. Pair observations by task and report uncertainty at the task level.
### Conclusion
The optional catalog covered every supplied question in its original wording. A routine change in politeness exposed a distinct limit in the matching sequence. The dashboard tests likewise showed why assignment and enforcement need separate evidence. For microfinance reporting, the most useful next test is whether the same authorized person receives the same correct answer across equivalent questions while a change in scope triggers a fresh decision.
---
## Reproduction and references
### Reproduction record
Code revision ca82976c2a4be6ffe261cdbb0a8c9145fe142b32. The companion evaluate.py and results.txt contain the transformations, exact bilingual strings and recorded output. Run from the repository root with Python 3.12.14 and project dependencies. The repository catalog test also requires jsonschema. Dashboard tests used Django 5.2.20. The normal project test runner uses the site's own settings.
`python docs/research/evaluate.py`
`python -m unittest discover -s agentic_ai/tests -p test_hr_catalog.py`
`python manage.py test agentic_ai.tests.test_policy_board`
### Data and disclosure
The study used repository fixtures and synthetic accounts. No production personnel or borrower data, interviews or live query logs were used. The repository is private. Organizational clearance, author attribution, funding and competing interest declarations require human confirmation before external submission. AI assistance was used for code inspection, test design, execution support and writing.
### References
[1] Yu T et al. Spider. EMNLP 2018, 3911–3921. doi.org/10.18653/v1/D18-1425
[2] Li J et al. Can LLM Already Serve as A Database Interface? NeurIPS 2023. arxiv.org/abs/2305.03111
[3] Yao S et al. ReAct. ICLR 2023. arxiv.org/abs/2210.03629
[4] Lewis P et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020. arxiv.org/abs/2005.11401
[5] Sandhu R et al. Role-Based Access Control Models. Computer 29(2), 1996. doi.org/10.1109/2.485845
[6] Hu V et al. Guide to Attribute Based Access Control Definition and Considerations. NIST SP 800-162. doi.org/10.6028/NIST.SP.800-162
[7] OpenAI. Inside our in-house data agent. openai.com/index/inside-our-in-house-data-agent/
[8] OpenSAFELY. Platform documentation. docs.opensafely.org
[9] Microsoft Learn. Row-level security with Power BI. learn.microsoft.com/en-us/fabric/security/service-admin-row-level-security
[10] BURO Bangladesh project. burodw1024/cloud, revision ca82976. Private GitHub repository. Components reviewed include hr_intent, hr_catalog, hr_reports, hr_oracle_adapter, mcp_gateway and policy_board.
[11] Peffers K et al. A Design Science Research Methodology for Information Systems Research. Journal of Management Information Systems 24(3), 2007. doi.org/10.2753/MIS0742-1222240302
