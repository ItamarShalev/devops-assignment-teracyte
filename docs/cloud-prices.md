# Real prices behind the cloud design

This file is an optional extra. The task names "Use real dated pricing" as an optional improvement.
The two required calculations use only the worksheet's hypothetical rates, and they are in
[ARCHITECTURE_AND_DECISIONS.md](../ARCHITECTURE_AND_DECISIONS.md). Nothing below is used in them.
Here are the same quantities at real list prices, and the prices behind choices that the main
document makes without numbers: the region, the managed services, and the network path.

- Prices are Azure list prices in USD, read on 2026-12-01; the MongoDB Atlas price is from MongoDB.
  They are not a quote and they change.
- Azure bills storage per GB. I apply those prices to the worksheet's GiB as the same unit. If
  Azure's GB is the decimal one, the storage amounts are about 7% higher.
- A month is 730 hours for hourly prices, and 30 days for the worksheet quantities.
- Nothing was deployed. No price here was measured on a bill.

## The result: a rough estimate of the monthly cost of this design

About 3,400 USD a month for the parts that the worksheet sizes. This is a rough estimate from
list prices, not a bill and not the whole cost of a company. USD a month, Sweden Central, the
worksheet's quantities. Two sizes are my assumptions, because the worksheet does not give them:
two regular D4s v5 nodes for the API and the worker, and a 2-vCore PostgreSQL server.

| Part | Based on | We pay | A cheaper way | It would cost | It would save | Why we did not take it |
|---|---|---|---|---|---|---|
| Storage of images and masks | 161,132.81 GiB kept; see the storage table below | 2,513.29 | move raw images to cool after 1 day, not 7 | 1,974.22 | 539.07 | the task fixes 7 hot days; a repeat analysis in the first week would pay per GiB read |
| Uploading images and masks | 1,000,000 writes a day x 30 x 0.05 / 10,000 | 150.00 | none at this number of files | 150.00 | 0.00 | - |
| Batch analysis | 120 node-hours a day x 30 x 0.037699 (Spot) | 135.72 | none: already Spot in the cheapest region | 135.72 | 0.00 | - |
| API and worker | 2 regular nodes x 0.204 x 730 (size assumed) | 297.84 | run them on Spot nodes | 55.04 | 242.80 | an interruption would hit customers directly |
| PostgreSQL | managed, 2 vCores, 0.187 x 730 (size assumed) | 136.51 | a pod in the cluster | 0.00 | 136.51 | backups, restore and upgrades become our work; a mistake costs data |
| MongoDB | Atlas M10, listed per month | 56.94 | a pod in the cluster | 0.00 | 56.94 | the same upkeep work, for a database |
| Redis | managed, 2 instances x 0.017 x 730 | 24.82 | a pod without a disk | 0.00 | 24.82 | a lost export request would be seen by a customer |
| Cluster management | AKS Standard tier, per cluster | 73.00 | the free tier | 0.00 | 73.00 | no uptime SLA while customers depend on the cluster |
| Network path to PostgreSQL and Redis | 2 private endpoints x 0.01 x 730 | 14.60 | PostgreSQL inside our network (VNet integration), one endpoint less | 7.30 | 7.30 | small; one method for both is simpler |
| Network path to the storage | service endpoint, no charge | 0.00 | none: already free | 0.00 | 0.00 | - |
| **Total** | | **3,402.72** | all of the above | **2,322.28** | **1,080.44** | |

- **Our design: 3,402.72.** Storage is 74% of it. That comes from the volume, 161,132.81 GiB
  kept at all times, and from the retention policy that the task fixes.
- **The cheapest possible: 2,322.28,** 1,080.44 less. It would run the API on Spot, keep three
  stateful services as pods that we maintain, and drop the SLA of the cluster. We pay that
  difference for stable service to customers and for less upkeep work.
- A pod is counted as 0.00 because it uses nodes that already run; its small disk would add
  under 1 USD a month. This assumes that the two regular nodes have spare room for the three
  pods, which was not sized. If they do not, another node is needed and the saving is smaller.
- The private endpoints also bill 0.01 per GB. That part is left out: the traffic to the
  databases is small, about 3 GB a month by my estimate, which is a few cents.

What our choices already save, each against the usual alternative:

| Choice | Against | Saves a month |
|---|---|---|
| The alternative storage policy | all hot for 30 days (2,883.93) | 370.64 |
| Spot for the analysis | regular nodes (612.00) | 476.28 |
| Service endpoint for the storage | a private endpoint (1,618.63) | 1,618.63 |
| **Total** | | **2,465.55** |

Bigger savings that are questions for the business, not design choices:

| Idea | Effect | Why it is not ours to decide |
|---|---|---|
| Keep images and masks 14 days, all hot | storage 1,365.93 instead of 2,513.29, about 46% less | how long the data must be kept is a business rule |
| Keep 14 days and still move to cool at day 7 | storage 2,369.53, only about 6% less, because the early delete grows | the same |
| Smaller images (compression, another format) | storage falls by the same share | the image format belongs to Dev and to the cameras |
| A one-year commitment for storage or nodes | a discount, not read | it ties us to one provider |

Not in the total, because the worksheet gives no quantity for them:

| Item | Unit price |
|---|---|
| A researcher: personal disk | 2.40 a month |
| A researcher with a GPU notebook 4 hours a day | 49.10 a month |
| Training on a Spot GPU node | 0.158249 an hour (0.558 regular) |
| Regular nodes for the analysis when no Spot is available | 0.204 an hour, only in those hours |
| The data disk and a standby server of PostgreSQL; Atlas backups and its private connection | not read |
| Logs, monitoring, a container registry, a public address, egress to customers | not read |

## Where each number comes from

| Mark | Source |
|---|---|
| API | Azure Retail Prices API, `https://prices.azure.com/api/retail/prices`, filtered by region and meter |
| Page | Azure pricing pages, read in a browser: `azure.microsoft.com/en-us/pricing/details/` + `private-link/`, `kubernetes-service/`, `azure-nat-gateway/`, `managed-disks/` |
| Portal | Azure portal, Resource Graph Explorer, table `SpotResources` (read-only query) |
| Atlas | `https://www.mongodb.com/pricing` |

The pricing pages show a default region that I did not choose; those rows are marked "page".

## Choosing the region

Prices per hour unless a unit is given. Source: API. Eviction rate: Portal, percent per hour.

| Item | Sweden Central | North Europe | West Europe | Israel Central |
|---|---|---|---|---|
| Node D4s v5, regular | 0.204 | 0.214 | 0.230 | 0.224 |
| Node D4s v5, Spot | 0.037699 | 0.049263 | 0.042504 | 0.041395 |
| GPU node NC4as T4 v3, regular | 0.558 | 0.587 | 0.658 | 0.724 |
| GPU node NC4as T4 v3, Spot | 0.158249 | 0.183085 | 0.321762 | 0.205326 |
| Blob hot LRS, per GB-month, first 51,200 GB | 0.0184 | 0.0220 | 0.0196 | 0.0200 |
| Blob hot LRS, per GB-month, next 460,800 GB | 0.017664 | 0.02112 | 0.018816 | 0.0192 |
| Blob cool LRS, per GB-month | 0.0100 | 0.0100 | 0.0100 | 0.01104 |
| PostgreSQL flexible server, general purpose, 2 vCores | 0.187 | 0.198 | 0.212 | 0.2332 |
| Azure Managed Redis, B0, one instance | 0.017 | 0.018 | 0.019 | 0.0726 |
| Managed disk E4, 32 GiB, per month | 2.40 | 2.40 | 2.40 | 2.88 |
| Spot eviction rate, node D4s v5 | 0-5 | 0-5 | 0-5 | 0-5 |
| Spot eviction rate, GPU node NC4as T4 v3 | 5-10 | 5-10 | 20+ | no row |

Sweden Central is the cheapest or tied on every line, and it is in the lower eviction band for
both sizes. Price and eviction rate decide only among regions that already pass the other
conditions: a regulation on where data may be kept, where the cameras and the data are today,
and customers in a certain place for whom the speed of the API matters. I do not know those
conditions here, so Sweden Central is the result of this comparison and not a final choice.

The portal query:

```text
SpotResources
| where type =~ 'microsoft.compute/skuspotevictionrate/location'
| where sku.name in~ ('standard_d4s_v5','standard_d4as_v5','standard_d8s_v5','standard_nc4as_t4_v3')
| where location in~ ('westeurope','northeurope','swedencentral','israelcentral')
| project sku=tostring(sku.name), location, evictionRate=tostring(properties.evictionRate)
```

## Storage policy at list prices (Sweden Central)

Quantities are the worksheet's. Prices: API. Other prices used: cool write operations 0.10 per
10,000, cool early delete 0.01 per GB.

| Step | Formula | USD a month |
|---|---|---|
| Baseline, all hot | 51,200 x 0.0184 + 109,932.81 x 0.017664 | 2,883.93 |
| Alternative, hot part | 48,828.13 x 0.0184 | 898.44 |
| Alternative, cool part | 112,304.69 x 0.01 | 1,123.05 |
| Early delete: 7 missing days of the 30-day minimum | 4,882.81 x 7 x 0.01 | 341.80 |
| Moving 500,000 images a day to cool | 15,000,000 operations x 0.10 / 10,000 | 150.00 |
| Alternative, total | 898.44 + 1,123.05 + 341.80 + 150.00 | 2,513.29 |
| Saving | 2,883.93 - 2,513.29 | 370.64 |

The worksheet gives a saving of 1,123.05. The real one is about a third of that, because hot
storage is cheaper there than 0.02, and because of the early delete and the move operations.

## Analysis compute at list prices (Sweden Central)

Assumption: one "node" of the worksheet is a D4s v5.

| Step | Formula | USD a month |
|---|---|---|
| Regular nodes | 100 x 30 x 0.204 | 612.00 |
| Spot nodes, with 20% retries | 100 x 1.2 x 30 x 0.037699 | 135.72 |
| Saving | 612.00 - 135.72 | 476.28 |

## Model delivery

| Case | Formula | Result |
|---|---|---|
| No cache | 2,000 x 1.5 GiB | 3,000 GiB a day |
| Cache on the node's disk | 4 x 1.5 GiB | 6 GiB a day |
| Transfer price inside one region (Page: bandwidth) | free | 0 USD |
| If the store were in another European region, no cache | 3,000 x 30 x 0.02 | 1,800.00 USD a month |
| If the store were in another European region, cache | 6 x 30 x 0.02 | 3.60 USD a month |

The shared-volume alternative: Azure Files premium, 0.192 per GB-month provisioned (API, West
Europe; not read for Sweden Central), 19.20 USD a month for 100 GiB.

## Managed services (Sweden Central)

| Service | Formula | USD a month |
|---|---|---|
| PostgreSQL, general purpose, 2 vCores, no standby | 0.187 x 730 | 136.51 |
| MongoDB Atlas, M10 (Atlas) | listed as "Starts at $56.94/month" | 56.94 |
| Azure Managed Redis, B0, two instances | 2 x 0.017 x 730 | 24.82 |
| Total | 136.51 + 56.94 + 24.82 | 218.27 |
| AKS, Standard tier with the uptime SLA (page) | listed per cluster | 73.00 |

Atlas says M10 and M20 are for small, non-critical workloads and recommends M30 and up for
heavy ones; M30 is listed at 0.54 an hour.

## Network path between the cluster and the storage

Private endpoint (page): 0.01 an hour, and 0.01 per GB in each direction.

| Step | Formula | USD a month |
|---|---|---|
| Data through the path: raw images read, masks written | 146,484.38 + 14,648.44 | 161,132.81 GiB |
| Through a private endpoint | 161,132.81 x 0.01 + 0.01 x 730 | 1,618.63 |
| Through a service endpoint | no extra charge | 0.00 |
| A private endpoint for one database | 0.01 x 730 | 7.30 |

## Notebooks and training

| Item | Formula | USD |
|---|---|---|
| Personal disk, 32 GiB standard SSD | per researcher | 2.40 a month |
| GPU notebook, 4 hours a day, 22 days | 88 x 0.558 | 49.10 a month |
| A forgotten GPU notebook, until the one-hour shutdown | 1 x 0.558 | 0.56 |
| Training GPU, regular against Spot | 0.558 against 0.158249 | Spot is 72% lower |

## Only for a move: what runs twice for two weeks

This is not the monthly cost of the system. It is only the fixed services that would run on
both sides while a new environment is tested. Storage and analysis do not run twice.
Azure list prices stand in for the unknown prices of the other provider. Assumption: two
regular nodes for the API and the worker.

| Item | USD a month |
|---|---|
| Two D4s v5 nodes: 2 x 0.204 x 730 | 297.84 |
| PostgreSQL | 136.51 |
| MongoDB Atlas M10 | 56.94 |
| Managed Redis | 24.82 |
| Two private endpoints | 14.60 |
| Total | 530.71 |
| Two weeks: 530.71 x 14 / 30 | 247.66 |

## Not read

- The price of the data disk of the PostgreSQL server.
- Whether Azure Managed Redis B0 may run in production with one instance.
- Prices at any provider other than Azure.
