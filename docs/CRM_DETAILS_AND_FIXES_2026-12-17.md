# CRM Details and Fixes (2026-12-17)

## 1) CRM Overview

This project is the **Manaswin NICT Institute Management CRM** (full-stack web app).

### Tech stack
- **Backend:** FastAPI + SQLAlchemy 2.x + Alembic + MySQL (PyMySQL)
- **Frontend:** React 19 + TypeScript + Vite + React Router + Axios
- **Auth:** JWT bearer token (`/api/auth/login`), role/module-based access control
- **Storage:** local uploads served through authenticated media routes

### Main modules
- Dashboard (role-based)
- Branches
- Students (profiles, documents, photo, portal account creation)
- Courses & Batches
- Staff & Performance
- Enrollments
- Admissions (public form + admin review/workflow)
- Enquiries
- Data Archive (CSV/XLS/XLSX import, read-only)
- Fees (fee plans, installments, payments, receipts, reminders, claims)
- Attendance
- Examinations (offline marks/results)
- Online Exams (question banks, CRM exams, external Google/Microsoft form links)
- Certificates & Marksheets (eligibility, issue, PDF/verification, branch format)
- LMS, Notifications, Email Templates, Placement, Finance, Franchises, Reports, Permissions

### Key backend structure
- `backend/app/main.py` – app startup, middleware, router registration
- `backend/app/api/` – REST endpoints (students, courses, batches, enrollments, fees, online_exams, certificates, branches, etc.)
- `backend/app/models/` – SQLAlchemy models
- `backend/app/schemas/` – Pydantic request/response schemas
- `backend/app/services/` – business helpers (permissions, external forms, fee receipt/payments, certificate rendering, etc.)
- `backend/migrations/` – Alembic migrations

### Key frontend structure
- `frontend/src/App.tsx` – routes and guards
- `frontend/src/layouts/AdminLayout.tsx` – sidebar/navigation + permission-based menu
- `frontend/src/services/api.ts` – Axios client (`VITE_API_BASE_URL`, bearer token)
- `frontend/src/utils/auth.ts` – stored user / module access helpers
- `frontend/src/pages/` – module pages (StudentsPage, CoursesPage, FeesPage, OnlineExamsPage, CertificatesPage, etc.)

### Roles (as used in code)
- Super Admin, Branch Admin, Staff, Faculty, Counsellor, Student, Parent
- Super Admin bypasses branch/module restrictions.
- Branch Admin is scoped to own branch; branch design updates are limited to certificate/marksheet settings.

---

## 2) Issues Reported and Fixes Applied

### Issue 1 — Students: Student ID series + auto-fix old entries + sort by Student ID
**Request**
- Student ID should be generated in a series.
- Older entries should automatically get changed.
- Add a filter/sort on Student ID so oldest/newest can be viewed.

**Root cause / previous behavior**
- Student IDs were generated randomly (`STU-<year>-<random hex>`) in `students` and `admissions` code paths.
- Student list API ordered by name only (`order_by(Student.full_name)`), and frontend had no Student ID sort control.

**Fix**
- Added a central sequential generator: `STU-0001`, `STU-0002`, ... (zero-padded, continues from max existing numeric `STU-` code).
- Updated student creation and admission-approval student creation to use the same generator.
- Added students list sort support in API: `sort=name_asc|name_desc|id_asc|id_desc|oldest|newest` (default `name_asc` for compatibility).
- Added frontend sort dropdown on Students page with **Student ID — oldest first / newest first** (plus name sort).
- Added an Alembic data migration that renumbers existing students into the series in chronological order (`created_at ASC, id ASC`) using a two-pass temp rename to avoid unique-key collisions.
- **Migration was applied to the configured local DB** (`alembic upgrade head`) so existing entries were renumbered.

**Files changed**
- `backend/app/services/student_codes.py` *(new)*
- `backend/app/api/students.py`
- `backend/app/api/admissions.py`
- `backend/migrations/versions/n2o3p4q5r6s7_renumber_student_codes_series.py` *(new)*
- `frontend/src/pages/StudentsPage.tsx`

---

### Issue 2 — Students: Enroll student in an active batch while adding student
**Request**
- While adding a student, provide an option to enroll in an active batch to avoid visiting multiple tabs.

**Root cause / previous behavior**
- Student creation only created the student record; enrollment required a separate Enrollments tab/workflow.

**Fix**
- Extended student create schema with optional `batch_id` and `admission_date`.
- Updated `POST /api/students` to optionally create an enrollment in the same transaction when `batch_id` is provided:
  - validates admission date is present
  - validates batch exists/is active and belongs to the selected branch
  - validates batch capacity
  - creates student + enrollment atomically (`flush` then `commit`)
- Updated Students page "Add student" modal with an **Enroll in batch (optional)** section:
  - loads active batches
  - shows only batches for the selected branch
  - sends `batch_id` + `admission_date` only for new-student creation
  - admission date defaults to today

**Files changed**
- `backend/app/schemas/student.py`
- `backend/app/api/students.py`
- `frontend/src/pages/StudentsPage.tsx`

---

### Issue 3 — Fees: Course fee total not including exam/registration/application fees in fee plan creation
**Request**
- In courses/batches/fees flow, course fees were not totaling up with exam fees and registration fees while creating a fee plan.

**Root cause / previous behavior**
- Backend fee overview returned only `course_fee = course.fee_amount`.
- Frontend prefilled the plan total from only `course_fee` and showed only that field.
- Course model also contains `registration_fee`, `exam_fee`, `application_fee`; these were not included in the suggested plan total.

**Fix**
- Extended fee overview API response to include:
  - `course_registration_fee`
  - `course_exam_fee`
  - `course_application_fee`
  - `course_total_fee` = tuition (`fee_amount`) + registration + exam + application
- Kept existing `course_fee` for compatibility.
- Updated Fees page plan modal to:
  - prefill total with the full course total (all fee components)
  - display a breakdown (tuition, registration, exam, application, total)
  - clarify label/hint: total includes registration/exam/application fees (still editable for negotiated fees)

**Files changed**
- `backend/app/schemas/fee.py`
- `backend/app/api/fees.py`
- `frontend/src/pages/FeesPage.tsx`

---

### Issue 4 — Online Exams: valid published Google Form link rejected
**Request**
- While creating an exam with Google Form, it gave an error like "Use link of google form which is published" even if the form was published.

**Root cause / previous behavior**
- Frontend and backend validators accepted only a narrow host/path shape (`docs.google.com` containing `/forms/`).
- Common published/real-world links could be rejected (notably `forms.gle` short links and `www.docs.google.com`; also improved handling for official forms subdomains). The UI/backend message was also not very helpful.

**Fix**
- Backend (`normalize_form_link`/`detect_provider`):
  - accepts `docs.google.com`, `www.docs.google.com`, official google form subdomains, and `forms.gle` short links
  - accepts Microsoft aliases (`www.forms.office.com`, `forms.cloud.microsoft`) as well
  - clearer validation message for Google links (example: published `/viewform` link)
- Frontend (`validateExternalFormUrl`): same acceptance rules/messages for consistency.
- Added/updated tests for common Google Forms link variants.

**Files changed**
- `backend/app/services/external_forms.py`
- `frontend/src/utils/externalForms.ts`
- `backend/tests/test_external_forms.py`

---

### Issue 5 — Certificates: only Super Admin and Branch Admin can alter formats; consistent across CRM
**Request**
- Only Super Admin and Branch Admin should be able to alter certificate/marksheet formats.
- Format should be consistent all over the CRM.

**Root cause / previous behavior**
- Frontend Certificates page allowed Staff to manage design (`canManageDesign` included Staff).
- Backend branch update "design" permission (`DesignUser`) also included Staff.
- Actual certificate/marksheet rendering already used branch-stored template settings (central source), but edit permission was too broad.

**Fix**
- Restricted design editing to **Super Admin and Branch Admin** only:
  - Frontend: removed Staff from `canManageDesign`; updated copy to state format is shared/consistent across CRM.
  - Backend: `DesignUser` now allows only Super Admin and Branch Admin for branch design updates.
- Consistency note: certificate/marksheet templates/colors/titles are stored on the branch and used by the certificate document renderer and preview, so the saved format is applied centrally for the selected branch.

**Files changed**
- `frontend/src/pages/CertificatesPage.tsx`
- `backend/app/api/branches.py`

---

## 3) Files Changed (summary)

### Backend
- `backend/app/services/student_codes.py` *(new)* – sequential student ID generator.
- `backend/app/api/students.py` – sequential ID use, list sort param, create-student optional batch enrollment.
- `backend/app/api/admissions.py` – use shared sequential student ID generator.
- `backend/app/schemas/student.py` – optional `batch_id` / `admission_date` on student create.
- `backend/app/schemas/fee.py` – fee overview includes course fee components/total.
- `backend/app/api/fees.py` – fee overview returns registration/exam/application/total fee components.
- `backend/app/services/external_forms.py` – accepts common published Google/Microsoft form URL variants.
- `backend/app/api/branches.py` – restrict certificate/marksheet design updates to Super Admin/Branch Admin.
- `backend/migrations/versions/n2o3p4q5r6s7_renumber_student_codes_series.py` *(new)* – renumber old student IDs to series.
- `backend/tests/test_external_forms.py` – added common Google Forms URL variant coverage.

### Frontend
- `frontend/src/pages/StudentsPage.tsx` – Student ID sort filter, optional batch enrollment during student creation.
- `frontend/src/pages/FeesPage.tsx` – fee plan prefill/summary includes registration + exam + application fees.
- `frontend/src/pages/OnlineExamsPage.tsx` – no logic change required; uses shared validator (validator updated).
- `frontend/src/utils/externalForms.ts` – accepts common published Google/Microsoft form URL variants.
- `frontend/src/pages/CertificatesPage.tsx` – restrict format editing to Super Admin/Branch Admin; updated consistency messaging.

### Docs
- `docs/CRM_DETAILS_AND_FIXES_2026-12-17.md` *(this document)*

---

## 4) Verification Performed

- Backend tests:
  - `cd backend && .venv/bin/python -m pytest tests/test_external_forms.py tests/test_student_intake_details.py tests/test_certificate_document.py -q`
  - Result: **11 passed, 7 subtests passed**
- Frontend build:
  - `cd frontend && npm run build`
  - Result: **build succeeded**
- Migration:
  - `cd backend && .venv/bin/alembic upgrade head`
  - Applied `n2o3p4q5r6s7_renumber_student_codes_series` (old student IDs renumbered).

## 5) Notes / Operational Considerations

- The student-ID renumber migration is a **data normalization** (not reversible to old random IDs). It was applied because the request required older entries to be changed automatically.
- Student IDs now follow the `STU-0001` series. New students (manual create, enquiry conversion, admission approval) use the same generator.
- Fee-plan total prefill now includes tuition + registration + exam + application fees; staff can still adjust for negotiated amounts before saving.
- Google Forms validation now accepts common published links including `https://docs.google.com/forms/.../viewform`, `?usp=...` variants, `www.docs.google.com`, and `forms.gle/...` short links.
- Certificate/marksheet format editing is restricted to Super Admin and Branch Admin; the saved branch format is used by certificate/marksheet rendering for consistent output.

---

## 6) Follow-up Fix (Enrollment ID series)

**Issue reported:** Student ID was fixed, but enrollment ID was still random/inconsistent.

**Fix**
- Added a central sequential enrollment-code generator: `ENR-0001`, `ENR-0002`, ... (`backend/app/services/enrollment_codes.py`).
- Updated all enrollment-code generation paths to use it:
  - `backend/app/api/enrollments.py` (manual enrollment creation)
  - `backend/app/api/students.py` (optional enrollment during student creation)
  - `backend/app/api/enquiries.py` (enquiry conversion enrollment)
  - `backend/app/api/admissions.py` (admission approval enrollment)
- Added Alembic migration `o3p4q5r6s7t8_renumber_enrollment_codes_series.py` and applied it to renumber existing enrollments in chronological order (`created_at ASC, id ASC`).
- Restarted backend so the new generator is active.

**Extra verification**
- Enrollments now: `ENR-0001` … `ENR-0008` (series, consistent).
- Python compile check passed for changed backend files.

**Files changed (follow-up)**
- `backend/app/services/enrollment_codes.py` *(new)*
- `backend/app/api/enrollments.py`
- `backend/app/api/students.py`
- `backend/app/api/enquiries.py`
- `backend/app/api/admissions.py`
- `backend/migrations/versions/o3p4q5r6s7t8_renumber_enrollment_codes_series.py` *(new)*
- `docs/CRM_DETAILS_AND_FIXES_2026-12-17.md` (updated)
