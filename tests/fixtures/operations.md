# Operations

A model with every kind of operation, used by the tests of the three frameworks.

```mermaid
classDiagram
    class Member {
        +String name
        +getName() String
        +isActive() Boolean
    }
    class Loan {
        <<view_class>>
        +String title
        +Date due
        +Status status
        +lateFee(Integer days) Real
        +renew(Member who, Status state, Date until, String notes [*]) Boolean
        +nextCode()$ String
        +validate()*
        +save()
        +price() Real
        +price(String currency) Real
        +toString() String
        +describe(Gadget item, amount)
    }
    class Status {
        <<enumeration>>
        OPEN
        CLOSED
    }
    Member "1" --> "*" Loan : loans
```
