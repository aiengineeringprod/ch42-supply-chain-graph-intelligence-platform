// Azure reference deployment for the Supply Chain Graph Intelligence Platform (Chapter 42).
// Container Apps (api, mcp, web) with one user-assigned managed identity each, Key Vault for secrets,
// PostgreSQL Flexible Server with pgvector allow-listed and TLS enforced, Azure OpenAI embeddings.
//
// NOT DEPLOYED. Validate with: bicep build deploy/azure/main.bicep --stdout > /dev/null
// Secrets never appear as Container App plain-text values: the apps reference Key Vault secrets through
// their managed identity. Secure parameters are used only as the input that writes the Key Vault secret.
//
// TODO (before a real deployment), see docs/production-readiness.md:
//   - logAnalyticsWorkspaceId: supply an existing Log Analytics workspace to enable the diagnostic setting.
//   - Private networking: Key Vault and PostgreSQL are reachable from public networks by default here
//     (Key Vault public access is Disabled, so Container Apps and the deploying client need a private endpoint).
//   - Container registry: images are passed in as parameters; add a registry with managed identity pull.

@description('Short name used in resource names (lowercase, 3-10 chars).')
@minLength(3)
@maxLength(10)
param prefix string = 'scgip'

@description('Azure region.')
param location string = resourceGroup().location

@description('Container images, built and pushed by your CI (not built by this template).')
param apiImage string
param mcpImage string
param webImage string

@description('PostgreSQL administrator login (not the application login).')
param pgAdminLogin string = 'scgipadmin'

@secure()
@minLength(16)
@description('PostgreSQL administrator password. Written to Key Vault only. Never commit a value.')
param pgAdminPassword string

@secure()
@minLength(32)
@description('JWT HS256 signing secret. Written to Key Vault only. Never commit a value.')
param jwtSecret string

@description('OIDC JWKS URL for production token validation (AUTH_MODE=oidc).')
param oidcJwksUrl string

@description('Azure OpenAI embedding deployment name (text-embedding-3-small, requested with dimensions=64).')
param embeddingDeployment string = 'text-embedding-3-small'

@description('Azure OpenAI chat deployment name. Empty means no chat deployment is configured.')
param chatDeployment string = ''

@description('Key Vault public network access. Disabled by default; enable only for a controlled bootstrap.')
@allowed([
  'Enabled'
  'Disabled'
])
param keyVaultPublicNetworkAccess string = 'Disabled'

@description('TODO: resource ID of an existing Log Analytics workspace for PostgreSQL diagnostic settings. Empty disables the diagnostic setting. Do not invent a value.')
param logAnalyticsWorkspaceId string = ''

@description('OTLP endpoint for FEATURE_OTEL_EXPORTER. Empty leaves the exporter unconfigured.')
param otlpEndpoint string = ''

// Feature flags: all default OFF (see docs/feature-flags.md).
@description('FEATURE_OIDC_JWKS')
param featureOidcJwks bool = false
@description('FEATURE_AZURE_OPENAI_EMBEDDINGS')
param featureAzureOpenAiEmbeddings bool = false
@description('FEATURE_AZURE_OPENAI_CHAT')
param featureAzureOpenAiChat bool = false
@description('FEATURE_OTEL_EXPORTER')
param featureOtelExporter bool = false
@description('FEATURE_RLS')
param featureRls bool = false
@description('FEATURE_SHARED_RATE_LIMIT')
param featureSharedRateLimit bool = false
@description('FEATURE_REQUIRE_DB_TLS')
param featureRequireDbTls bool = false
@description('FEATURE_PUBLIC_DOCS')
param featurePublicDocs bool = false
@description('FEATURE_PUBLIC_METRICS')
param featurePublicMetrics bool = false

var suffix = uniqueString(resourceGroup().id)
var acaEnvName = '${prefix}-env-${suffix}'
var pgName = '${prefix}-pg-${suffix}'
var aoaiName = '${prefix}-aoai-${suffix}'
var logName = '${prefix}-log-${suffix}'
var kvName = '${prefix}-kv-${suffix}'

// Built-in role "Key Vault Secrets User" (read secret values).
var kvSecretsUserRoleId = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
// Built-in role "Cognitive Services OpenAI User" (data-plane access with Entra ID, needed because local auth is disabled).
var openAiUserRoleId = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd')

// ---------- Identities (one user-assigned identity per Container App) ----------

resource apiIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${prefix}-id-api-${suffix}'
  location: location
}

resource mcpIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${prefix}-id-mcp-${suffix}'
  location: location
}

resource webIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${prefix}-id-web-${suffix}'
  location: location
}

// ---------- Key Vault (RBAC only, purge protection, restricted by default) ----------

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: kvName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enablePurgeProtection: true
    softDeleteRetentionInDays: 90
    publicNetworkAccess: keyVaultPublicNetworkAccess
    networkAcls: {
      defaultAction: 'Deny'
      bypass: 'AzureServices'
    }
  }
}

// Secret values come from secure parameters at deployment time and are never output.
var pgUrl = 'postgresql+asyncpg://${pgAdminLogin}:${uriComponent(pgAdminPassword)}@${pg.properties.fullyQualifiedDomainName}:5432/scgip?sslmode=require'

resource kvDatabaseUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'database-url'
  properties: {
    value: pgUrl
    contentType: 'text/plain; DATABASE_URL'
  }
}

resource kvJwtSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'jwt-secret'
  properties: {
    value: jwtSecret
    contentType: 'text/plain; JWT_SECRET'
  }
}

// Key Vault Secrets User for each identity, scoped to the vault.
resource kvRoleApi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, apiIdentity.id, kvSecretsUserRoleId)
  scope: kv
  properties: {
    roleDefinitionId: kvSecretsUserRoleId
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvRoleMcp 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, mcpIdentity.id, kvSecretsUserRoleId)
  scope: kv
  properties: {
    roleDefinitionId: kvSecretsUserRoleId
    principalId: mcpIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvRoleWeb 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, webIdentity.id, kvSecretsUserRoleId)
  scope: kv
  properties: {
    roleDefinitionId: kvSecretsUserRoleId
    principalId: webIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// ---------- Log Analytics and Container Apps environment ----------

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 90
  }
}

resource acaEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: acaEnvName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        // Known exception: the Container Apps environment needs the workspace shared key for log shipping.
        // It is not an application secret and is not exposed to any container.
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

// ---------- PostgreSQL Flexible Server ----------

resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: pgName
  location: location
  sku: {
    name: 'Standard_B2ms'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: pgAdminLogin
    administratorLoginPassword: pgAdminPassword
    storage: { storageSizeGB: 64 }
    backup: { backupRetentionDays: 14, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
    // TODO: move to VNet integration / private access for production. Public access is enabled here
    // only so the firewall rule below lets Container Apps reach the server.
    network: { publicNetworkAccess: 'Enabled' }
  }
}

// Allow Azure-internal connections (Container Apps egress). Broad: replace with private access for production.
resource pgFirewallAzure 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-12-01-preview' = {
  parent: pg
  name: 'AllowAzureServices'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

// pgvector (VECTOR) must be allow-listed before CREATE EXTENSION vector succeeds. PGCRYPTO is used by the Alembic migration.
resource pgExtensions 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-12-01-preview' = {
  parent: pg
  name: 'azure.extensions'
  properties: {
    value: 'VECTOR,PGCRYPTO'
    source: 'user-override'
  }
}

// TLS is enforced on the server. Clients must also request TLS (sslmode=require in DATABASE_URL).
resource pgRequireTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-12-01-preview' = {
  parent: pg
  name: 'require_secure_transport'
  properties: {
    value: 'ON'
    source: 'user-override'
  }
  dependsOn: [
    pgExtensions
  ]
}

resource pgDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-12-01-preview' = {
  parent: pg
  name: 'scgip'
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
  dependsOn: [
    pgRequireTls
  ]
}

// TODO: supply logAnalyticsWorkspaceId to enable. Empty value skips the resource.
resource pgDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (!empty(logAnalyticsWorkspaceId)) {
  name: '${pgName}-diag'
  scope: pg
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        categoryGroup: 'allLogs'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

// ---------- Azure OpenAI (embeddings; local key auth disabled, Entra ID only) ----------

resource aoai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: aoaiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: aoaiName
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: true
  }
}

resource aoaiEmbedding 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: aoai
  name: embeddingDeployment
  sku: { name: 'Standard', capacity: 10 }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
  }
}

// API identity may call the OpenAI data plane with Entra ID (the key-based adapter needs a key; see report).
resource aoaiRoleApi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(aoai.id, apiIdentity.id, openAiUserRoleId)
  scope: aoai
  properties: {
    roleDefinitionId: openAiUserRoleId
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// ---------- Container Apps ----------

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-api'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${apiIdentity.id}': {}
    }
  }
  dependsOn: [
    kvRoleApi
    kvDatabaseUrl
    kvJwtSecret
  ]
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      ingress: { external: true, targetPort: 8000, transport: 'http' }
      secrets: [
        {
          name: 'database-url'
          keyVaultUrl: '${kv.properties.vaultUri}secrets/database-url'
          identity: apiIdentity.id
        }
        {
          name: 'jwt-secret'
          keyVaultUrl: '${kv.properties.vaultUri}secrets/jwt-secret'
          identity: apiIdentity.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'APP_ENV', value: 'production' }
            { name: 'AUTH_MODE', value: 'oidc' }
            { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
            { name: 'SEED_DEMO', value: 'false' }
            { name: 'ERP_WRITE_MODE', value: 'disabled' }
            { name: 'ERP_FAULT_MODE', value: 'none' }
            // Keep hash until FEATURE_AZURE_OPENAI_EMBEDDINGS is enabled and verified (see the feature flags below).
            { name: 'EMBEDDING_PROVIDER', value: 'hash' }
            { name: 'AZURE_OPENAI_ENDPOINT', value: aoai.properties.endpoint }
            { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: embeddingDeployment }
            { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT', value: chatDeployment }
            { name: 'OTEL_EXPORTER_OTLP_ENDPOINT', value: otlpEndpoint }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'FEATURE_OIDC_JWKS', value: string(featureOidcJwks) }
            { name: 'FEATURE_AZURE_OPENAI_EMBEDDINGS', value: string(featureAzureOpenAiEmbeddings) }
            { name: 'FEATURE_AZURE_OPENAI_CHAT', value: string(featureAzureOpenAiChat) }
            { name: 'FEATURE_OTEL_EXPORTER', value: string(featureOtelExporter) }
            { name: 'FEATURE_RLS', value: string(featureRls) }
            { name: 'FEATURE_SHARED_RATE_LIMIT', value: string(featureSharedRateLimit) }
            { name: 'FEATURE_REQUIRE_DB_TLS', value: string(featureRequireDbTls) }
            { name: 'FEATURE_PUBLIC_DOCS', value: string(featurePublicDocs) }
            { name: 'FEATURE_PUBLIC_METRICS', value: string(featurePublicMetrics) }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: { path: '/healthz', port: 8000 }
            }
            {
              type: 'Readiness'
              httpGet: { path: '/readyz', port: 8000 }
            }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
}

resource mcp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-mcp'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${mcpIdentity.id}': {}
    }
  }
  dependsOn: [
    kvRoleMcp
    kvDatabaseUrl
    kvJwtSecret
  ]
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      ingress: { external: false, targetPort: 9000, transport: 'http' }
      secrets: [
        {
          name: 'database-url'
          keyVaultUrl: '${kv.properties.vaultUri}secrets/database-url'
          identity: mcpIdentity.id
        }
        {
          name: 'jwt-secret'
          keyVaultUrl: '${kv.properties.vaultUri}secrets/jwt-secret'
          identity: mcpIdentity.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'mcp'
          image: mcpImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'APP_ENV', value: 'production' }
            { name: 'AUTH_MODE', value: 'oidc' }
            { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'ERP_WRITE_MODE', value: 'disabled' }
            { name: 'FEATURE_OIDC_JWKS', value: string(featureOidcJwks) }
            { name: 'FEATURE_REQUIRE_DB_TLS', value: string(featureRequireDbTls) }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 1 }
    }
  }
}

resource web 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-web'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${webIdentity.id}': {}
    }
  }
  dependsOn: [
    kvRoleWeb
  ]
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      ingress: { external: true, targetPort: 80, transport: 'http' }
    }
    template: {
      containers: [
        {
          name: 'web'
          image: webImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output apiFqdn string = api.properties.configuration.ingress.fqdn
output webFqdn string = web.properties.configuration.ingress.fqdn
output postgresHost string = pg.properties.fullyQualifiedDomainName
output keyVaultName string = kv.name
