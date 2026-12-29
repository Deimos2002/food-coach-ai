// Makes the deletion-ledger share available in a Container Apps environment that other apps
// use too. The account key is read here and stays inside Azure.

param environmentName string
param ledgerAccountName string
param ledgerGroup string

resource cae 'Microsoft.App/managedEnvironments@2024-03-01' existing = {
  name: environmentName
}

resource ledgerAccount 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: ledgerAccountName
  scope: resourceGroup(ledgerGroup)
}

resource ledgerStorage 'Microsoft.App/managedEnvironments/storages@2024-03-01' = {
  parent: cae
  name: 'foodcoach-ledger'
  properties: {
    azureFile: {
      accountName: ledgerAccountName
      accountKey: ledgerAccount.listKeys().keys[0].value
      shareName: 'ledger'
      accessMode: 'ReadWrite'
    }
  }
}

output environmentId string = cae.id
output ledgerStorageName string = ledgerStorage.name
