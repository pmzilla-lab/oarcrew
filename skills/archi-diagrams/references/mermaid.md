# Mermaid, the safe subset

Quote a label holding brackets, commas or colons. Do not name a node `end`.

```mermaid
flowchart LR
  user[User]
  subgraph inside [Trusted]
    api[API] -->|reads and writes, SQL| db[(Database)]
  end
  user -->|sends a request, HTTPS| api
```

```mermaid
sequenceDiagram
  participant A as App
  participant S as Service
  A->>S: request
  alt accepted
    S-->>A: result
  else refused
    S-->>A: error and its code
  end
```

```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Done : confirmed
  Pending --> Cancelled : user cancels
  Done --> [*]
```

Entity relationships: `erDiagram`, links written `A ||--o{ B : owns`.

The C4 keywords of Mermaid are experimental: draw context and containers as a flowchart.
