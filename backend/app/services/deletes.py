from __future__ import annotations

from sqlalchemy import delete, select

from app.models.admission import AdmissionApplication
from app.models.attendance import Attendance
from app.models.certificate import Certificate
from app.models.enquiry import Enquiry
from app.models.enrollment import Enrollment
from app.models.examination import ExamMark
from app.models.fee import FeeInstallment, FeePlan, Payment, PaymentClaim
from app.models.lms import AssignmentSubmission, LessonProgress, QuizAttempt
from app.models.notification import Notification
from app.models.online_exam import ExamAnswer, ExamAttempt
from app.models.parent import ParentStudentLink
from app.models.placement import PlacementApplication
from app.models.student import Student
from app.models.student_document import StudentDocument
from app.models.user import User


def _delete_payments_for_installments(db, installment_ids: list[int]) -> None:
    if not installment_ids:
        return
    # Claims may reference payments; detach before deleting payments.
    claims = list(db.scalars(select(PaymentClaim).where(PaymentClaim.installment_id.in_(installment_ids))).all())
    for claim in claims:
        claim.payment_id = None
    db.flush()
    db.execute(delete(PaymentClaim).where(PaymentClaim.installment_id.in_(installment_ids)))
    db.execute(delete(Payment).where(Payment.installment_id.in_(installment_ids)))


def delete_fee_plan(db, plan: FeePlan) -> None:
    installment_ids = list(db.scalars(select(FeeInstallment.id).where(FeeInstallment.fee_plan_id == plan.id)).all())
    _delete_payments_for_installments(db, installment_ids)
    if installment_ids:
        db.execute(delete(FeeInstallment).where(FeeInstallment.fee_plan_id == plan.id))
    db.delete(plan)


def delete_payment_record(db, payment: Payment) -> None:
    from decimal import Decimal

    # Delete claims that point to this payment.
    db.execute(delete(PaymentClaim).where(PaymentClaim.payment_id == payment.id))
    db.flush()
    installment = db.get(FeeInstallment, payment.installment_id)
    db.delete(payment)
    db.flush()
    # Recompute installment status after payment removal.
    if installment is not None:
        paid_dec = sum(
            (p.amount for p in db.scalars(select(Payment).where(Payment.installment_id == installment.id)).all()),
            Decimal("0"),
        )
        if paid_dec <= 0:
            installment.status = "pending"
        elif paid_dec < installment.amount:
            installment.status = "partial"
        else:
            installment.status = "paid"


def delete_enrollment_records(db, enrollment_ids: list[int]) -> None:
    if not enrollment_ids:
        return

    # Online exam attempts/answers
    attempt_ids = list(db.scalars(select(ExamAttempt.id).where(ExamAttempt.enrollment_id.in_(enrollment_ids))).all())
    if attempt_ids:
        db.execute(delete(ExamAnswer).where(ExamAnswer.attempt_id.in_(attempt_ids)))
        db.execute(delete(ExamAttempt).where(ExamAttempt.id.in_(attempt_ids)))

    # Offline exam marks
    db.execute(delete(ExamMark).where(ExamMark.enrollment_id.in_(enrollment_ids)))

    # Certificates
    db.execute(delete(Certificate).where(Certificate.enrollment_id.in_(enrollment_ids)))

    # Attendance
    db.execute(delete(Attendance).where(Attendance.enrollment_id.in_(enrollment_ids)))

    # LMS
    db.execute(delete(LessonProgress).where(LessonProgress.enrollment_id.in_(enrollment_ids)))
    db.execute(delete(AssignmentSubmission).where(AssignmentSubmission.enrollment_id.in_(enrollment_ids)))
    db.execute(delete(QuizAttempt).where(QuizAttempt.enrollment_id.in_(enrollment_ids)))

    # Fee plans/payments/claims
    plan_ids = list(db.scalars(select(FeePlan.id).where(FeePlan.enrollment_id.in_(enrollment_ids))).all())
    for plan_id in plan_ids:
        plan = db.get(FeePlan, plan_id)
        if plan is not None:
            delete_fee_plan(db, plan)

    # Admissions linked to enrollment -> detach
    admissions = list(db.scalars(select(AdmissionApplication).where(AdmissionApplication.enrollment_id.in_(enrollment_ids))).all())
    for adm in admissions:
        adm.enrollment_id = None

    # Notifications referencing enrollment
    notifs = list(db.scalars(select(Notification).where(Notification.enrollment_id.in_(enrollment_ids))).all())
    for n in notifs:
        n.enrollment_id = None

    db.flush()
    db.execute(delete(Enrollment).where(Enrollment.id.in_(enrollment_ids)))


def delete_student_permanently(db, student: Student) -> None:
    student_id = student.id

    # detach references that should be preserved
    for enquiry in db.scalars(select(Enquiry).where(Enquiry.student_id == student_id)).all():
        enquiry.student_id = None
    for adm in db.scalars(select(AdmissionApplication).where(AdmissionApplication.student_id == student_id)).all():
        adm.student_id = None
        adm.enrollment_id = None
    for notif in db.scalars(select(Notification).where(Notification.student_id == student_id)).all():
        notif.student_id = None

    db.execute(delete(StudentDocument).where(StudentDocument.student_id == student_id))
    db.execute(delete(ParentStudentLink).where(ParentStudentLink.student_id == student_id))
    db.execute(delete(PlacementApplication).where(PlacementApplication.student_id == student_id))

    # Claims directly linked to student (in case any remain)
    claim_ids = list(db.scalars(select(PaymentClaim.id).where(PaymentClaim.student_id == student_id)).all())
    if claim_ids:
        db.execute(delete(PaymentClaim).where(PaymentClaim.student_id == student_id))

    enrollment_ids = list(db.scalars(select(Enrollment.id).where(Enrollment.student_id == student_id)).all())
    delete_enrollment_records(db, enrollment_ids)

    # Delete linked student login user if present.
    user_id = student.user_id
    db.delete(student)
    db.flush()
    if user_id is not None:
        user = db.get(User, user_id)
        if user is not None:
            # Only delete if no other student points to it.
            other = db.scalar(select(Student.id).where(Student.user_id == user_id))
            if other is None:
                db.delete(user)

from app.models.attendance import AttendanceSession
from app.models.batch import Batch
from app.models.course import Course
from app.models.examination import ExamSubject, Examination
from app.models.lms import Assignment, Lesson, LessonMaterial, LessonVideo, Quiz, QuizOption, QuizQuestion, CourseModule
from app.models.online_exam import BankQuestion, ExamQuestion, OnlineExam, QuestionBank


def delete_examination_records(db, exam_ids: list[int]) -> None:
    if not exam_ids:
        return
    subject_ids = list(db.scalars(select(ExamSubject.id).where(ExamSubject.examination_id.in_(exam_ids))).all())
    if subject_ids:
        db.execute(delete(ExamMark).where(ExamMark.exam_subject_id.in_(subject_ids)))
        db.execute(delete(ExamSubject).where(ExamSubject.id.in_(subject_ids)))
    db.execute(delete(Examination).where(Examination.id.in_(exam_ids)))


def delete_online_exam_records(db, exam_ids: list[int]) -> None:
    if not exam_ids:
        return
    attempt_ids = list(db.scalars(select(ExamAttempt.id).where(ExamAttempt.exam_id.in_(exam_ids))).all())
    if attempt_ids:
        db.execute(delete(ExamAnswer).where(ExamAnswer.attempt_id.in_(attempt_ids)))
        db.execute(delete(ExamAttempt).where(ExamAttempt.id.in_(attempt_ids)))
    db.execute(delete(ExamQuestion).where(ExamQuestion.exam_id.in_(exam_ids)))
    db.execute(delete(OnlineExam).where(OnlineExam.id.in_(exam_ids)))


def delete_batch_permanently(db, batch: Batch) -> None:
    batch_id = batch.id
    # Enrollments (and all dependent records)
    enrollment_ids = list(db.scalars(select(Enrollment.id).where(Enrollment.batch_id == batch_id)).all())
    delete_enrollment_records(db, enrollment_ids)

    # Offline exams
    exam_ids = list(db.scalars(select(Examination.id).where(Examination.batch_id == batch_id)).all())
    delete_examination_records(db, exam_ids)

    # Online exams scoped to batch: detach or delete? delete them (batch-specific)
    online_exam_ids = list(db.scalars(select(OnlineExam.id).where(OnlineExam.batch_id == batch_id)).all())
    delete_online_exam_records(db, online_exam_ids)
    # Any other online exams referencing batch should be null (FK is SET NULL) but clear just in case.
    for exam in db.scalars(select(OnlineExam).where(OnlineExam.batch_id == batch_id)).all():
        exam.batch_id = None

    # Attendance sessions (cascade exists, but be explicit)
    db.execute(delete(AttendanceSession).where(AttendanceSession.batch_id == batch_id))

    # Admissions referencing batch -> detach batch (nullable)
    for adm in db.scalars(select(AdmissionApplication).where(AdmissionApplication.batch_id == batch_id)).all():
        adm.batch_id = None

    db.flush()
    db.delete(batch)


def delete_course_permanently(db, course: Course) -> None:
    course_id = course.id

    # Batches first (they depend on course)
    batch_ids = list(db.scalars(select(Batch.id).where(Batch.course_id == course_id)).all())
    for batch_id in batch_ids:
        batch = db.get(Batch, batch_id)
        if batch is not None:
            delete_batch_permanently(db, batch)
    db.flush()

    # Question banks / online exams (course-level)
    online_exam_ids = list(db.scalars(select(OnlineExam.id).where(OnlineExam.course_id == course_id)).all())
    delete_online_exam_records(db, online_exam_ids)

    bank_ids = list(db.scalars(select(QuestionBank.id).where(QuestionBank.course_id == course_id)).all())
    if bank_ids:
        # Source question FK is SET NULL on exam_questions.
        db.execute(delete(BankQuestion).where(BankQuestion.bank_id.in_(bank_ids)))
        db.execute(delete(QuestionBank).where(QuestionBank.id.in_(bank_ids)))

    # LMS content
    # Assignments/submissions
    assignment_ids = list(db.scalars(select(Assignment.id).where(Assignment.course_id == course_id)).all())
    if assignment_ids:
        db.execute(delete(AssignmentSubmission).where(AssignmentSubmission.assignment_id.in_(assignment_ids)))
        db.execute(delete(Assignment).where(Assignment.id.in_(assignment_ids)))

    # Quizzes
    quiz_ids = list(db.scalars(select(Quiz.id).where(Quiz.course_id == course_id)).all())
    if quiz_ids:
        question_ids = list(db.scalars(select(QuizQuestion.id).where(QuizQuestion.quiz_id.in_(quiz_ids))).all())
        if question_ids:
            db.execute(delete(QuizOption).where(QuizOption.question_id.in_(question_ids)))
            db.execute(delete(QuizQuestion).where(QuizQuestion.id.in_(question_ids)))
        db.execute(delete(QuizAttempt).where(QuizAttempt.quiz_id.in_(quiz_ids)))
        db.execute(delete(Quiz).where(Quiz.id.in_(quiz_ids)))

    # Modules/lessons/materials/videos/progress
    module_ids = list(db.scalars(select(CourseModule.id).where(CourseModule.course_id == course_id)).all())
    if module_ids:
        lesson_ids = list(db.scalars(select(Lesson.id).where(Lesson.module_id.in_(module_ids))).all())
        if lesson_ids:
            db.execute(delete(LessonProgress).where(LessonProgress.lesson_id.in_(lesson_ids)))
            db.execute(delete(LessonMaterial).where(LessonMaterial.lesson_id.in_(lesson_ids)))
            db.execute(delete(LessonVideo).where(LessonVideo.lesson_id.in_(lesson_ids)))
            db.execute(delete(Lesson).where(Lesson.id.in_(lesson_ids)))
        db.execute(delete(CourseModule).where(CourseModule.id.in_(module_ids)))

    # Admissions referencing this course: remove them (and their payments/docs) because course_id is required.
    from app.models.admission import AdmissionPayment, AdmissionDocument
    admission_ids = list(db.scalars(select(AdmissionApplication.id).where(AdmissionApplication.course_id == course_id)).all())
    if admission_ids:
        db.execute(delete(AdmissionPayment).where(AdmissionPayment.application_id.in_(admission_ids)))
        db.execute(delete(AdmissionDocument).where(AdmissionDocument.application_id.in_(admission_ids)))
        db.execute(delete(AdmissionApplication).where(AdmissionApplication.id.in_(admission_ids)))

    db.flush()
    db.delete(course)
