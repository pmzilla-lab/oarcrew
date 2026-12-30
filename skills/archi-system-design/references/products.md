# Questions by kind of product, and hosting

## Personal and mobile apps

First question: is a server needed at all? Without sharing or synchronisation, local storage is enough. Then: offline use, synchronisation conflicts, secure storage of tokens, distribution, old versions still installed.

## Internal web tools

Monolith, sign-in through the organisation's identity provider, simple roles, log of sensitive actions. Then: hosting often imposed (treat it as a constraint, not a choice), backups, who maintains it if its author leaves.

## Products with several client organisations

The central decision is the isolation of data between clients. Also: billing, limits per client, export and deletion of data.

| Option | Strength | Limit | When |
|---|---|---|---|
| Shared database, filtered per client inside the database | simplest and cheapest | one filter error exposes a client | by default, with isolation tests |
| One schema per client | clearer separation | heavier migrations | few clients with different needs |
| One database per client | strong isolation | cost and operation | contractual requirement |

## Hosting

| Option | Fits when | Limit | Move on when |
|---|---|---|---|
| Local machine or home server | personal use | availability, remote access | other people depend on it |
| Managed platform | little time for operations | price at scale, dependence on the supplier | cost exceeds a rented server, operations included |
| Rented server with containers | stable cost, the skill is there | updates, backups and security are yours | one server is no longer enough |
| Large cloud provider | strong load swings, high requirements | complexity, cost hard to predict | |

No price is written from memory: a price has its date and source, or it is left out.
