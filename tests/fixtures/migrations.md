# Hard cases

Models that are easy to migrate wrongly: used by the tests of the initial migration of the Django target.

```mermaid
classDiagram
    class Auditable {
        <<abstract>>
        +String note [0..1]
    }
    class Stamped {
        <<abstract>>
        +DateTime createdAt
    }
    class Account {
        +String name
        +Status status
    }
    class Status {
        <<enumeration>>
        open
        closed
    }
    class Profile {
        +String bio [0..1]
    }
    class Person {
        +String name
    }
    class Employee {
        +String badge
    }
    class Manager {
        +Integer level
    }
    class Customer {
        +String vip [0..1]
    }
    class Department {
        +String title
    }
    class Team {
        +String title
    }
    class Tag {
        +String label
    }
    class Receipt {
        +String code
    }
    class Task {
        +String title
    }
    Auditable <|-- Account
    Stamped <|-- Account
    Auditable <|-- Task
    Stamped <|-- Receipt
    Person <|-- Employee
    Employee <|-- Manager
    Person <|-- Customer
    Auditable "*" --> "0..1" Tag : category
    Account "1" --> "1" Profile : profile
    Employee "*" --> "0..1" Employee : boss
    Department "1" --> "*" Team : teams
    Team "1" --> "*" Department : parent
    Task "*" --> "*" Tag : tags
    Task "*" --> "*" Task : related
    Task "1" --> "*" Task : children
    Account "1" --> "*" Task : tasks
    Account "1" --> "*" Task : reviewed
```

```yaml uml2fmw
classes:
  Auditable:
    ordering: note
    verbose_name: audited thing
  Account:
    verbose_name: ledger account
  Stamped: {}
  Person:
    ordering: name
  Employee: {}
  Manager:
    ordering: -level
  Customer: {}
  Department:
    ordering: title
associations:
  Auditable.category: {inverse: audited_items}
```
