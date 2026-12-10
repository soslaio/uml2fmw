# Library models in Markdown

This file is a model for uml2fmw. The class diagrams below are plain Mermaid (GitHub and most Markdown viewers draw
them), and the `yaml uml2fmw` block after each one gives what Mermaid has no syntax for: tagged values, roles,
documentation and the name of the other end of an association. The file has two diagrams, so choose one:

```bash
uml2fmw examples/library.md --diagram Catalog --framework django
uml2fmw examples/library.md --diagram 2 --framework fastapi
```

## Catalog

Books, their authors and publishers.

```mermaid
---
title: Catalog
---
classDiagram
    class Person {
        <<abstract>>
        +String name
        +String email [0..1]
    }
    class Author {
        +String biography [0..1]
    }
    class Publisher {
        +String name
    }
    class Genre {
        <<enumeration>>
        fiction
        non fiction
        poetry
    }
    class Book {
        <<view_class>>
        +String isbn
        +String title
        +Genre genre
        +Date published [0..1]
        +int pages [0..1]
        +nextCode()$ String
        +getTitle() String
    }
    Person <|-- Author
    Author "1..*" --> "*" Book : books
    Publisher "1" --> "*" Book : books
    note for Book "A title in the catalog."
```

```yaml uml2fmw
project: Catalog
roles: [admin, editor, reader]
view_roles: [reader, editor]
create_roles: [editor]
update_roles: [editor]
classes:
  Book:
    ordering: title
    attributes:
      isbn: {primary_key: true, max_length: 20}
      title: {max_length: 200, unique: true}
      genre: {default: fiction}
      pages: {documentation: Number of printed pages}
  Publisher:
    attributes:
      name: {max_length: 120, unique: true}
associations:
  Author.books: {inverse: authors}
  Publisher.books: {inverse: publisher, on_delete: PROTECT}
```

## Loans

Members borrow books. A loan belongs to its member and is deleted with it (a composition).

```mermaid
---
title: Loans
---
classDiagram
    class Member {
        +String name
        +String card [0..1]
    }
    class Loan {
        +Date lentOn
        +Date returnedOn [0..1]
        +Status status
        +lateFee(int days) float
    }
    class Status {
        <<enumeration>>
        open
        returned
        late
    }
    Member "1" *-- "*" Loan : loans
```

```yaml uml2fmw
project: Loans
roles: [admin, librarian]
classes:
  Member:
    attributes:
      name: {max_length: 120}
      card: {unique: true, max_length: 20}
  Loan:
    attributes:
      status: {default: open}
associations:
  Member.loans: {inverse: member}
```
