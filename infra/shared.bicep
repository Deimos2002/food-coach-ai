// The private app in a Container Apps environment shared with other projects, for an Azure
// account that allows only one. Same app and jobs as main.bicep, but the database is outside
// Azure (its addresses are in the vault) and there is no private network, log or alert rule.
// Needs bootstrap.bicep first. Deploy into the bootstrap resource group: docs/deploy.md.

param location string = 'italynorth'

@description('The existing Container Apps environment and its resource group.')
param environmentName string
param environmentGroup string

@description('Public image, pinned by digest: ghcr.io/<owner>/<repo>@sha256:...')
@minLength(36)
param image string

param keyVaultName string
param ledgerAccountName string
param backupAccountName string

@description('Entra tenant id. Required: an empty value would switch off the tid/scp checks.')
@minLength(36)
param allowedTid string

@description('Object id of the single allowed user.')
@minLength(36)
param allowedOid string

@description('Client id of the API app registration: the audience of its v2 tokens.')
@minLength(36)
param entraAudience string

param aoaiEndpoint string
param coachPriceInPer1k string
param coachPriceOutPer1k string

@description('The French Ciqual table (ANSES, open licence) is fetched when the job runs.')
param ciqualUrl string = 'https://ciqual.anses.fr/assets/cms-files/aa2f9d380409ae5a/Table_Ciqual_2025_FR_2025_11_03.xlsx'

param importCommand array = [
  'sh'
  '-c'
  'python -c "import urllib.request as r; r.urlretrieve(\'${ciqualUrl}\', \'/tmp/ciqual.xlsx\')" && python -m app.importers.ciqual /tmp/ciqual.xlsx && python -m app.importers.curated catalogue_data && python -m app.importers.supermarket catalogue_data/supermarket-france.csv.gz'
]

var loginEndpoint = environment().authentication.loginEndpoint

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource idApi 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'id-api'
}

resource idOps 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'id-ops'
}

module ledger 'modules/shared-ledger.bicep' = {
  name: 'foodcoach-ledger'
  scope: resourceGroup(environmentGroup)
  params: {
    environmentName: environmentName
    ledgerAccountName: ledgerAccountName
    ledgerGroup: resourceGroup().name
  }
}

module api 'modules/api.bicep' = {
  name: 'api'
  params: {
    location: location
    environmentId: ledger.outputs.environmentId
    ledgerStorageName: ledger.outputs.ledgerStorageName
    apiImageDigest: image
    idApiId: idApi.id
    keyVaultUri: kv.properties.vaultUri
    allowedTid: allowedTid
    allowedOid: allowedOid
    entraIssuer: '${loginEndpoint}${allowedTid}/v2.0'
    entraAudience: entraAudience
    jwksUrl: '${loginEndpoint}${allowedTid}/discovery/v2.0/keys'
    aoaiEndpoint: aoaiEndpoint
    coachPriceInPer1k: coachPriceInPer1k
    coachPriceOutPer1k: coachPriceOutPer1k
    coachLlmEnabled: true
  }
}

module jobs 'modules/jobs.bicep' = {
  name: 'jobs'
  params: {
    location: location
    environmentId: ledger.outputs.environmentId
    ledgerStorageName: ledger.outputs.ledgerStorageName
    jobImageDigest: image
    idOpsId: idOps.id
    idOpsClientId: idOps.properties.clientId
    keyVaultUri: kv.properties.vaultUri
    backupAccountName: backupAccountName
    importCommand: importCommand
  }
}

output apiFqdn string = api.outputs.fqdn
