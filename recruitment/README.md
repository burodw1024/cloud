# Agentic CV screening

Run `python manage.py migrate` after deploying the application image. Grant
`recruitment.screen_cv` to the HR reviewers group in Django admin. Each user
sees only their own vacancies, even with the same group membership. Open
**CV screening** in the workspace or visit `/agentic/recruitment/`.

Set `RECRUITMENT_OLLAMA_URL` on the Django server to a trusted internal Ollama
base URL (without /api) with bge-m3:latest installed. Restart the web pods.
When enabled, the server sends the vacancy criteria and extracted CV text
to /api/embed. Keep inference traffic private and disable body logging.
Without this variable or on inference failure, results explicitly show keyword
mode. Test with synthetic data first. Confirm the BGE-M3 label and review
retrieved excerpts with HR before enabling real applicants.

Upload up to 20 files sequentially. Each request processes one document,
up to 5 MB, 15 PDF pages, 64 passages and 20 requirements. Set appropriate
ingress body limits, worker resource limits and request timeouts. Restrict
uploads to trusted HR staff and scan incoming files before use. No OCR.
DOCX body paragraphs and top-level tables are extracted, not embedded images,
headers or text boxes. Check the originals separately.

The interface shows up to two passages per requirement. Semantic retrieval
can return irrelevant results even when no skill is present. The software
does not rate or reject applicants. Keep criteria job-related. Reviewers
must check the source before recording a decision.

Protect database access and backups as HR records. Excerpts can include
personal data or the full text of short CVs. Original uploads and embeddings
are not retained by this app. Delete the vacancy at the end of the approved
retention period to remove its applications, excerpts and review history.
There is no automatic retention schedule.

Run tests with
`python manage.py test recruitment --settings=agentic_ai.tests.settings`.

## Advanced review

Apply migration 0002 with `python manage.py migrate`. Existing reviews are
preserved. The dashboard shows current decisions across your vacancies and
for each vacancy. Pending includes reopened applications. Select two to
four CVs within one vacancy to compare their excerpts by requirement.

**Ask Agentic** lives inside a vacancy to keep HR searches separate from
general chat and shared reports. Ask “Find candidates with SQL”, then
“Who also used Airflow?”. Each follow-up adds literal terms. Reset to
start over. Search checks saved passages only, so a missing keyword can
reflect incomplete retrieval. It cannot evaluate years, negation or OR logic.

**Analyze CV and draft interview questions** sends saved passages and
requirements to the configured Ollama /api/chat endpoint on demand. The
default RECRUITMENT_CHAT_MODEL is qwen3.5:9b. The same endpoint interprets
search queries without receiving applicant records for that task. Check
your Ollama version supports JSON output and think=false. Only quotes
verified against their source excerpt are accepted. Category labels and
questions are model suggestions requiring review. Templates fill missing
questions. With no endpoint, search uses local tokens and interview guides
use templates. Analysis is saved with the application and removed on
vacancy deletion. Allow for synchronous inference timeouts on your proxy.

**Optional BGE reranking** requires a trusted internal Hugging Face Text
Embeddings Inference server running BAAI/bge-reranker-v2-m3. Set
RECRUITMENT_RERANK_URL to its base URL, without /rerank. A model listed by
Ollama alone does not supply this API. When configured, new uploads send
each requirement and up to eight retrieved passages to POST /rerank
(query, texts). The response must be a list of index and score objects.
The app reorders passages within a CV only. Timeout or invalid results
preserve the original retrieval and display a fallback label. Old uploads
are unchanged. Leave this setting empty to disable the extra service.
