# Nouramooz as a learning ecosystem

The topic is the centre: every subject is split into topics, and each topic is where a student
learns, practises, asks and gets help.

## Built
- Practise: question bank, mock exams, spaced review, repeated topics.
- Plan: daily plan, exam dates and a term page; an opt-in coach agent that builds the plan from the student's progress.
- Learn: topic pages with AI-drafted lessons (admin publishes), a course tutor; textbook upload with page citations.
- Connect: questions and answers per topic, study groups, shared text notes, reporting and moderation.
- Teach: classes, assignments, announcements, unanswered student questions.
- Remind: Bale messages for reviews, exams, assignments, announcements, answers and a daily study-group summary.

## Rules that must hold
- The tutor never says where questions come from or which files exist (`api/app/tutor.py`, tested).
- No tutor during a timed mock exam or assignment.
- Students see only approved questions and published lessons.
- Posts show a name and a role, never a phone number.

## Not built yet
- Real textbooks: the upload screen and page citations are built, but no book we may use has been added.
- Descriptive (long-answer) questions.
- Weekly summaries for teachers in Bale.
- Real SMS, database migrations, deployment on an Iranian host.
