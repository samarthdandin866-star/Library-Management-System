# ShelfTrack — Library Management System

## Problem and objective
Libraries need accurate book availability, member records, issue dates and return dates. ShelfTrack provides one interface for catalogue CRUD, member registration and circulation.

## Features
- Dashboard with titles, copies, members, active and overdue loans.
- Add, edit, search and delete books; unique catalogue code / ISBN.
- Register, edit, search and delete members; unique email.
- Issue a book to a member with a due date, only if a copy is available.
- Prevent duplicate active loans for the same book/member.
- Return a book; availability updates automatically.
- Filter active, overdue and returned loans.
- Preserve records with loan history; reject operations that violate inventory consistency.
- Sample records automatically seeded the first time the database is created.

## Setup
Python 3.10+; no extra dependencies. Run `python server.py` or double-click `run.bat`. Open **http://127.0.0.1:8001**.

## Architecture
Browser → Python HTTP routes → SQLite. HTML is rendered on the server. Forms POST data, backend validates, database changes are committed, and browser redirects to updated records.

Tables:
- books (id PK, title, author, isbn unique, copies)
- members (id PK, name, email unique, joined)
- loans (id PK, book_id FK, member_id FK, issued, due, returned)
- settings (seed flag)

Availability = total copies minus loans where returned is NULL. Issue uses BEGIN IMMEDIATE to prevent simultaneous users from over-lending inventory.

## Demonstration
1. Browse Books and add a book with ISBN DEMO-001, author Demo Author, one copy.
2. Register a member using a fictional email.
3. Open Issue & return; choose the new book/member and issue with a future due date.
4. Go to Books and show availability is zero; attempt to issue the same book again and show the validation.
5. Return the loan; show availability restored and the loan record marked Returned.
6. Show search and dashboard statistics.

## Tests
`python -m unittest test_app -v` runs five live HTTP integration tests covering navigation, CRUD, inventory, returns and input validation.

## Limitations
Local staff-workspace prototype without user authentication. It does not handle fines, reservation queues, barcode scanning or multiple library branches. It must not be exposed publicly without further security features.
