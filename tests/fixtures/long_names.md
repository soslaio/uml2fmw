# Sistema de Anotação de Vocabulário de Inglês Diagrama UML

A project whose name makes the tables of Django longer than the identifier limit of PostgreSQL, so Django shortens
them with a hash.

```mermaid
classDiagram
    class Palavra {
        +String texto
    }
    class Exemplo {
        +String frase
    }
    class Usuario {
        +String nome
    }
    Palavra "1" --> "*" Exemplo : exemplos
    Usuario "*" --> "*" Palavra : palavras
```
