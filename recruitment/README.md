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
