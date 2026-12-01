# The storage, with Terraform

The checks of this folder need only Docker and reach no cloud: `make tf-check` and
`make tf-lint`. Everything below is for a **real deployment**, which is optional.

A real deployment needs a few things that Terraform cannot create for itself: the place that
holds its state, and the identities that GitHub signs in as. They are created **once**, by a
person, with the commands below. You need the Azure CLI signed in (`az login`), the GitHub
CLI signed in (`gh auth login`), and the role "Owner" on the subscription, because the
commands give roles to others.

No key or password is created anywhere. GitHub signs in with OIDC, a short-lived token.

## 1. Names

Choose the names once. The state account name must be free in all of Azure.

```bash
LOCATION=swedencentral
STATE_GROUP=rg-terraform-state
STATE_ACCOUNT=tfstate$(openssl rand -hex 4)
REPO=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
SUBSCRIPTION=$(az account show --query id --output tsv)
```

## 2. The place for the state

A storage account with one container. Shared keys are off, so it is reached only with an
identity.

```bash
az group create --name $STATE_GROUP --location $LOCATION
```

```bash
az storage account create --name $STATE_ACCOUNT --resource-group $STATE_GROUP \
  --location $LOCATION --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 \
  --allow-blob-public-access false --allow-shared-key-access false
```

```bash
az storage container-rm create --name tfstate --storage-account $STATE_ACCOUNT \
  --resource-group $STATE_GROUP
```

```bash
STATE_ID=$(az storage account show --name $STATE_ACCOUNT --resource-group $STATE_GROUP \
  --query id --output tsv)
```

Let yourself read and write the state, for runs from a laptop:

```bash
az role assignment create --role "Storage Blob Data Contributor" --scope $STATE_ID \
  --assignee-object-id $(az ad signed-in-user show --query id --output tsv) \
  --assignee-principal-type User
```

## 3. Two identities for GitHub

One for the plan of a pull request, which may only read. One for the apply after a merge,
which may change things. Azure trusts each one for a single kind of job of this repository.

GitHub names the repository in its token in its own way. This prints the start of that name:

```bash
PREFIX=$(gh api repos/$REPO/actions/oidc/customization/sub --jq .sub_claim_prefix)
```

**The plan identity: read only.**

```bash
az identity create --name id-github-terraform-plan --resource-group $STATE_GROUP \
  --location $LOCATION
```

```bash
az identity federated-credential create --name github-pull-request \
  --identity-name id-github-terraform-plan --resource-group $STATE_GROUP \
  --issuer https://token.actions.githubusercontent.com \
  --audiences api://AzureADTokenExchange --subject "$PREFIX:pull_request"
```

```bash
PLAN_PRINCIPAL=$(az identity show --name id-github-terraform-plan \
  --resource-group $STATE_GROUP --query principalId --output tsv)
```

```bash
az role assignment create --role Reader --scope /subscriptions/$SUBSCRIPTION \
  --assignee-object-id $PLAN_PRINCIPAL --assignee-principal-type ServicePrincipal
```

```bash
az role assignment create --role "Storage Blob Data Reader" --scope $STATE_ID \
  --assignee-object-id $PLAN_PRINCIPAL --assignee-principal-type ServicePrincipal
```

**The apply identity: may change the subscription.**

```bash
az identity create --name id-github-terraform --resource-group $STATE_GROUP \
  --location $LOCATION
```

```bash
az identity federated-credential create --name github-production \
  --identity-name id-github-terraform --resource-group $STATE_GROUP \
  --issuer https://token.actions.githubusercontent.com \
  --audiences api://AzureADTokenExchange --subject "$PREFIX:environment:production"
```

```bash
APPLY_PRINCIPAL=$(az identity show --name id-github-terraform \
  --resource-group $STATE_GROUP --query principalId --output tsv)
```

```bash
az role assignment create --role Contributor --scope /subscriptions/$SUBSCRIPTION \
  --assignee-object-id $APPLY_PRINCIPAL --assignee-principal-type ServicePrincipal
```

```bash
az role assignment create --role "Storage Blob Data Contributor" --scope $STATE_ID \
  --assignee-object-id $APPLY_PRINCIPAL --assignee-principal-type ServicePrincipal
```

## 4. What GitHub needs to know

Four identifiers and two names. The identifiers are not credentials: nobody can sign in with
them. They are stored as secrets only so that GitHub hides them in the logs.

```bash
gh secret set AZURE_PLAN_CLIENT_ID --body "$(az identity show \
  --name id-github-terraform-plan --resource-group $STATE_GROUP --query clientId --output tsv)"
```

```bash
gh secret set AZURE_CLIENT_ID --body "$(az identity show \
  --name id-github-terraform --resource-group $STATE_GROUP --query clientId --output tsv)"
```

```bash
gh secret set AZURE_TENANT_ID --body "$(az account show --query tenantId --output tsv)"
```

```bash
gh secret set AZURE_SUBSCRIPTION_ID --body "$SUBSCRIPTION"
```

```bash
gh variable set TFSTATE_RESOURCE_GROUP --body "$STATE_GROUP"
```

```bash
gh variable set TFSTATE_STORAGE_ACCOUNT --body "$STATE_ACCOUNT"
```

The environment that the apply job runs in. Only a protected branch may use it:

```bash
gh api --method PUT repos/$REPO/environments/production \
  -F "deployment_branch_policy[protected_branches]=true" \
  -F "deployment_branch_policy[custom_branch_policies]=false"
```

## 5. Deploy

Put a storage account name that is free in all of Azure in `terraform.tfvars`.

**Through GitHub:** open a pull request that changes this folder. The workflow `ci-infra`
shows the plan. Merging it makes a new plan from the merged code and applies it.

**From a laptop,** with Terraform 1.17 installed, in this folder:

```bash
export ARM_SUBSCRIPTION_ID=$(az account show --query id --output tsv)
```

```bash
terraform init -backend-config=resource_group_name=$STATE_GROUP \
  -backend-config=storage_account_name=$STATE_ACCOUNT
```

```bash
terraform plan
```

```bash
terraform apply
```

## How the workflow behaves

- **The plan job** signs in as the identity that can only read. It takes no lock on the state,
  because that identity cannot write there. A plan that reads the state in the middle of an
  apply can show a wrong picture; the next run corrects it.
- **The apply job** runs only for the commit that is the head of `main` at that moment. A run of
  an older commit, such as a run that somebody starts again, stops before it changes anything.
- **Two merges in a row:** a running apply is never cancelled, because it holds the lock on
  the state. Only one apply can wait behind it, and GitHub does not promise which one it
  keeps. If it keeps the older one, that run stops at the check above, and nothing is
  applied. The same happens when a change that does not touch `infra/` is merged right
  after one that does: the apply sees a newer head and stops.
- **The way out, in both cases:** start the workflow by hand. In the Actions tab choose
  `ci-infra`, then "Run workflow" on `main`. That run is at the head of `main`, so it
  applies everything. Started on another branch it stops, because only `main` may use the
  `production` environment.
- **Dependabot:** GitHub gives its pull requests no secrets, so a plan cannot sign in, and the
  job is skipped. After a merge the push comes from the person who merged, so the apply job
  looks at the author of the last commit of the push. The repository allows only rebase and
  squash merges, which keep the author, so a pull request of the bot alone is skipped. When a
  person adds the last commit and the pull request is merged with a rebase, that person is the
  author and the apply runs. With a squash the author is the bot, and it is skipped.
- **A pull request from a fork** gets no secrets either, and its plan is skipped.
- **Known limit:** the workflow starts on changes in `infra/` and in its own file. A change to
  the `tf-plan` or `tf-apply` target in the Makefile is first used by the next such change.
- Who may merge, and which kinds of merge are allowed, are settings of the repository and not
  code. EVIDENCE.md prints them.

## 6. Clean up

Removes the storage account and **everything in it**, models included:

```bash
terraform destroy
```

Removes the state and the two identities, when the project is over:

```bash
az group delete --name $STATE_GROUP
```

The two roles on the subscription stay behind as empty entries after that. This lists them,
and `az role assignment delete --ids <id>` removes one:

```bash
az role assignment list --scope /subscriptions/$SUBSCRIPTION \
  --query "[?principalName==''].{id:id, role:roleDefinitionName}" --output table
```
