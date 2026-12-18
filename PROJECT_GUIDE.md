# Library Management System — ShelfTrack

**Introduction:** This system helps a library manage books, members and borrowing records. I can create and search book records, register members, issue a book and record its return. The backend maintains available copies and prevents issuing books when the inventory is exhausted.

**Problem:** Manual registers make it difficult to track availability and due dates.

**Architecture:** Browser forms → Python HTTP backend → SQLite tables for books, members and loans.

**Main algorithm:** Availability = total copies – active loans. A loan is active when its returned value is NULL. Before issuing, the backend checks that the book/member exist, the due date is valid and a copy remains. Issuing happens within a database transaction.

**Demo:** Add a one-copy book, register a member, issue it, show zero copies available, return it, and show availability is restored.

**Viva questions**
- What is the primary key? A unique identifier for one database record, such as id.
- What is a foreign key? A reference between related tables; for example, loans.book_id references books.id.
- How is stock maintained? Total copies are stored; availability is computed from active loans.
- What happens when no copies are available? The issue operation is rejected with a message.
- Why use a transaction? To prevent conflicting operations from creating invalid inventory records.
- What can be improved? Reservations, fines, barcode scanning and staff authentication.
