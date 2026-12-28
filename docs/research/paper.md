# Wording and access in multilingual microfinance reporting
## A controlled study of the BURO Bangladesh HR router
### Abstract
A branch manager asking for an employee count can change the wording without changing the intended report. Adding a branch code, however, can change which records belong in the answer. A reporting assistant must distinguish those two kinds of change. This study examines how the BURO Bangladesh application selects human resources reports and assigns access to them. It combines inspection of a fixed software revision with paired tests of its deterministic question router and synthetic tests of its administration dashboard.
The optional catalog raised operation matches from 16 to 43 on 43 supplied English prompts. Adding the word “Please” reduced matches to 16. A longer polite introduction reduced them to zero. In a separate experiment, a narrowly defined retry recovered the complete original plan for all 43 questions under both introductions. The same retry returned no plan for any of the 86 variants carrying an additional branch clause. Across 250 constructed English and Bangla pairs, only six pairs reproduced the reference plan in both languages. English prompts reused catalog wording, so this result measures template coverage under an asymmetric design. A separate eligibility test observed the expected decision for all 128 synthetic configurations.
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
**RQ4** How often do constructed English and Bangla variants reproduce the same reference plan, and what happens on phrases outside the retry rule?
---
## What counts as a successful report
### Behavioral tests and database tests
A test suite can ask whether a system behaves consistently when an input changes in a predictable way. CheckList distinguishes capabilities from overall accuracy [12]. Applied here, repeated spaces form an invariance test. A request for a different branch changes the underlying task. A router that ignores both changes might look robust if evaluation records only the operation name. We therefore record the returned plan and separately ask whether a new condition survived.
Work on text-to-SQL distinguishes query form from query meaning. Zhong et al. evaluate SQL against multiple database states [13]. RAT-SQL models links between the question and schema elements [14]. In the present case, an operation identifier stands between those two levels. A successful match says which report to run. Different data states, particularly transfers between branches, are still needed to test whether the report computes the intended quantity.
### Language coverage and evidence quality
Joshi et al. describe unequal language representation in NLP research [15]. A similar imbalance can arise within a single application when English templates carry most of its approved vocabulary. The relevant design decision is whether each business operation has examples in both languages. A bilingual interface label alone supplies no evidence about that coverage.
Following the reporting principles of dataset documentation [16] and model cards [17], we retain provenance, intended use and exclusions with the results. The Bangla prompts are synthetic and have not been independently validated by BURO employees. Several deliberately preserve English job titles and alphanumeric identifiers. They test this implementation on specific strings and cannot characterize the fluency of Bangla speakers.
### Unit of analysis
Design science evaluates artifacts against a purpose [18]. Here the artifact is a route from a staff question to a constrained request for information. The experiment has three units of observation. The fixture test examines an operation label, the paired test examines a full plan and the policy test examines a local permission decision. Pooling the three into an overall success percentage would have no defensible interpretation.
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
**Table 2.** Hits count matches to the original operation. For the branch stress test, a hit would require inspection of the added filter. No other operation was returned in any cell. These 430 condition-level outcomes represent repeated conditions on the same 43 questions.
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
## 7   Paired English and Bangla evaluation
### Construction of the 500 inputs
We took the first 25 questions in file order from the 43 English fixtures. Each received one AI-assisted Bangla rendering. Ten paired forms were applied to each task, including the unmodified strings. The resulting 250 pairs share 25 underlying tasks. Each Bangla form expresses the corresponding request as closely as practical, but the phrasing and politeness conventions vary. Mechanical concatenation can produce awkward or redundant wording.
The reference is the complete extended-mode plan for the original English question. Both languages are compared to this same object. A match requires equality of every returned key and value. A null plan in both languages earns no credit. By construction the English originals match exactly. This is a test of consistency with existing software behavior. A reference plan may itself implement a mistaken interpretation.
|Frame in English|English|Bangla|English retry|
|Original|25|5|25|
|Please|9|1|25|
|Could you please|0|1|25|
|Kindly|0|0|0|
|Can you tell me|0|0|0|
|I want to know|0|0|0|
|Please tell me|0|0|0|
|Report on|0|0|0|
|Show me|9|0|9|
|Trailing please|0|0|0|
**Table 4.** Exact matches out of 25 per cell. Rows identify paired forms by their English wording. The script records the Bangla strings. The English-only retry left all Bangla outcomes unchanged.
**RQ4.** Both languages reproduced the same reference in 6 of 250 pairs before retry and 7 after retry. Across all 500 original inputs, every failure was an absent plan. A missing plan may lead to a clarification or another route in the full application.
---
## Sensitivity to wording and task selection
### Separating recovery from generalization
The retry increased English full-plan matches from 43 to 84 of 250. Its gain of 41 occurred entirely in the two forms used to design the retry. On the other seven modified forms, both methods matched 9 of 175 requests. Even “Please tell me” failed when stripping “Please” left an unfamiliar introduction. The evaluation supports a narrow repair for two phrases. It provides no evidence for a general improvement on other forms.
The original Bangla forms matched five plans covering total headcount, employment status, gender, branch and female headcount. Only the branch summary also matched both prefixed Bangla variants that returned a plan. Those two successes refer to the same underlying task. Counting them as independent successes would inflate the apparent breadth of support.
### Resampling whole tasks
We sampled 25 task identifiers with replacement 10,000 times using seed 73. Each draw kept all ten forms of each selected task together. The table gives the empirical 2.5th and 97.5th percentiles of the resampled match rates [19]. Using the same draws across conditions preserves pairing. These ranges describe sensitivity to the mixture of supplied tasks. They exclude uncertainty from alternative translations, speakers, template choices and business domains.
|Condition|Exact matches|Task resampling range|
|English|43 / 250 (17.2%)|14.0% to 21.2%|
|English with retry|84 / 250 (33.6%)|32.0% to 35.6%|
|Bangla, either method|7 / 250 (2.8%)|0.8% to 5.6%|
**Table 5.** Descriptive ranges for this constructed suite. The sample was deliberately selected, so these are not population confidence intervals for staff queries.
### Interpreting the language difference
The reference process strongly favors English. A fairer comparison would elicit each language independently from the same business scenario and have reviewers agree on an expected plan before running either input. Until then, the most useful result is a list of uncovered requests for the report designer.
---
## 8   Policy decisions and routing cost
### Exhaustive combinations for one tool
A separate experiment created one synthetic Audit group, one module and a single query tool whose allowed role was Audit. Seven binary flags specified account activity, module activity, tool activity, group membership, explicit policy presence, tool selection and expiry. Each of the 128 combinations used a fresh ordinary user. With no explicit policy, selection and expiry have no effect. The grid therefore repeats some effective states.
The expected rule requires an active account, module and tool. With an explicit policy the user must have a current selection for that tool. Otherwise the Audit group must include the user. We compared this rule with membership in the gateway’s authorized tool names. The test exercised the Django models with SQLite and supplied local defaults for outbound service configuration.
|Policy condition|Eligible|Denied|Differences|
|Group path|4|60|0|
|Explicit selection path|2|62|0|
|Total|6|122|0|
**Table 6.** Four group-path grants reflect the two ignored flags. Two explicit grants reflect both possible group memberships. The counts describe the chosen grid, not the prevalence of access among staff.
### Timing the router alone
A single Python process ran one shuffled warm-up pass over the 500 inputs followed by five shuffled passes per method. Each method used the same shuffle seed. The elapsed time for a single call was measured with a monotonic high-resolution timer. Across 2,500 calls per method, the median and nearest-rank 95th percentile were 0.552 and 2.627 ms for the router and 0.705 and 3.100 ms with retry.
The host exposed an AMD EPYC 7763 and a quota equivalent to two CPUs. The router always ran first. Scheduling noise, order effects and cache state make small differences difficult to interpret. No language model, network, Oracle query, rendering or concurrent user load contributed to this timing. It cannot predict the response time of the deployed application.
---
## A protocol for measuring answer correctness
### Construct a reference before asking the assistant
Use fictional employees and two test branches, A and B. One employee currently in B received two letters while assigned to A. A second employee still in A received one letter in A. For the same reporting interval, the correct totals depend on the business definition. All dates fall within the interval. Neither employee appears in the live system.
|Question for branch A|Expected|Reason|
|Letters by recorded branch|3|All three were recorded in A.|
|People by recorded branch|2|The first person appears twice.|
|Letters by current branch|1|The first employee moved to B.|
|People by current branch|1|Only the second person remains.|
**Table 7.** Worked example for a future integration test. These are arithmetic expectations from a constructed scenario, not observed database outputs.
### Test the access boundary separately
Have the report owner decide whether authority follows the recorded office, current assignment or both. Give one account access to A, one to B and one to neither. With the recorded-office rule, an A-only aggregate request can include all three letters even if employee details remain prohibited. Verify the filter before grouping, then repeat through the export path and after a change of assignment. Record each decision and compare it with a separately approved matrix.
### Governance and deployment
NIST guidance on zero trust and AI risk management supports repeated authorization and explicit ownership of evaluation [20, 21]. The OpenSAFELY study illustrates how analysis can be organized around sensitive records [22]. These sources offer design precedents. They confer no certification on this software. Before a field trial, assign separate owners for business definitions, access approval and audit review. Stop testing if an unauthorized row is returned. Preserve the incident record without copying employee details into research logs.
---
## 9   Discussion and conclusion
### Engineering implications
The contrast between “Please” and “for branch 0253” suggests a useful acceptance test for future changes. A release should preserve the full plan when a courtesy phrase is added. For a new geographical qualifier, it should either represent the qualifier explicitly and verify permission or request clarification. The observed retry gives developers a small candidate change to evaluate. It has not been added to the production router. Any implementation should also test negation, dates, quoted names and mixed Bangla and English requests.
The cost of losing a branch constraint differs from the cost of asking a user to rephrase. A future evaluation should report omitted constraints, unexpected grants, unnecessary refusals and correct answers separately. Combining them into one accuracy number would obscure which errors could expose sensitive information.
### Limits and field evaluation
The sample came from existing templates and contains few independent language variations. The comparison does not isolate every difference between default and extended behavior. It measures neither Oracle results nor full agent responses. The local tests exclude live directory changes, concurrent administrators, scheduled delivery, caches and downstream exports. On-premises hosting alone provides no assurance about where a model provider processes a request.
A field study should replace the generated pairs with 250 independently written tasks, each expressed in English and Bangla. Report owners should specify the authorized scope, expected filters and reference result before testing. Reserve whole task families for evaluation to reduce overlap with template development. Compare manual reporting and the assistant under identical permissions using synthetic data first. Record answer agreement, unauthorized disclosures, clarification rates and median and 95th percentile completion times. Pair observations by task and report uncertainty at the task level.
### Conclusion
The optional catalog covered every supplied question in its original wording. A routine change in politeness exposed a distinct limit in the matching sequence. The dashboard tests likewise showed why assignment and enforcement need separate evidence. For microfinance reporting, the most useful next test is whether the same authorized person receives the same correct answer across equivalent questions while a change in scope triggers a fresh decision.
---
## Reproduction and disclosure
### Reproduction record
Code revision ca82976c2a4be6ffe261cdbb0a8c9145fe142b32. The companion evaluate.py and results.txt contain the transformations, exact bilingual strings and recorded output. Run from the repository root with Python 3.12.14 and project dependencies. The catalog test used jsonschema 4.26.0. Dashboard tests used Django 5.2.20. Run the scripts in fresh interpreters. The project test command uses site settings. The isolated runner below supplies test settings instead.
`python docs/research/evaluate.py`
`python -m unittest discover -s agentic_ai/tests -p test_hr_catalog.py`
`python manage.py test agentic_ai.tests.test_policy_board`
`python docs/research/paired.py --rows`
`python docs/research/matrix.py`
`python docs/research/dashboard_tests.py`
`python docs/research/verify.py paired-results.jsonl`
### Reading the companion files
The paired script writes one JSON line per input with task, frame, language, question, English reference and both outputs. Run it from a clean working directory at the repository root. It writes paired-results.jsonl there. Check task and frame counts before comparing results. The stored timings are a single observation and will vary. The matrix script uses a separate in-memory database. The dashboard runner supplies a minimal URL configuration and stand-in settings. Neither script requires Oracle or a production login.
The renderer uses ReportLab 4.4.9 from the research directory. Markdown page boundaries correspond to the PDF sections. The original application revision remains the target for replication even after documentation commits. Institutional access to the application is necessary for exact replication.
### Data and disclosure
The study used repository fixtures and synthetic accounts. No production personnel or borrower data, interviews or live query logs were used. The repository is private. Organizational clearance, author attribution, funding and competing interest declarations require human confirmation before external submission. AI assistance was used for code inspection, test design, execution support and writing.
---
## References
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
[12] Ribeiro MT et al. Beyond Accuracy. Behavioral Testing of NLP Models with CheckList. ACL 2020. doi.org/10.18653/v1/2020.acl-main.442
[13] Zhong R et al. Semantic Evaluation for Text-to-SQL with Distilled Test Suites. EMNLP 2020. doi.org/10.18653/v1/2020.emnlp-main.29
[14] Wang B et al. RAT-SQL. ACL 2020. doi.org/10.18653/v1/2020.acl-main.677
[15] Joshi P et al. The State and Fate of Linguistic Diversity and Inclusion in the NLP World. ACL 2020. doi.org/10.18653/v1/2020.acl-main.560
[16] Gebru T et al. Datasheets for Datasets. Communications of the ACM 64(12), 2021. doi.org/10.1145/3458723
[17] Mitchell M et al. Model Cards for Model Reporting. FAT* 2019. doi.org/10.1145/3287560.3287596
[18] Hevner AR et al. Design Science in Information Systems Research. MIS Quarterly 28(1), 2004. doi.org/10.2307/25148625
[19] Efron B. Bootstrap Methods. Another Look at the Jackknife. Annals of Statistics 7(1), 1979. doi.org/10.1214/aos/1176344552
[20] Rose S et al. Zero Trust Architecture. NIST SP 800-207, 2020. doi.org/10.6028/NIST.SP.800-207
[21] Tabassi E. Artificial Intelligence Risk Management Framework 1.0. NIST, 2023. doi.org/10.6028/NIST.AI.100-1
[22] Williamson EJ et al. Factors associated with COVID-19-related death using OpenSAFELY. Nature 584, 2020. doi.org/10.1038/s41586-020-2521-4
