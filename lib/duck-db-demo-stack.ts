import * as path from 'node:path';
import {
  CfnOutput, Duration, RemovalPolicy, Stack, StackProps, TimeZone,
  aws_ec2 as ec2, aws_ecr_assets as ecrAssets, aws_ecs as ecs, aws_glue as glue,
  aws_iam as iam, aws_logs as logs, aws_rds as rds, aws_s3 as s3, aws_s3_assets as s3Assets,
  aws_scheduler as scheduler, aws_scheduler_targets as targets,
} from 'aws-cdk-lib';
import { Construct } from 'constructs';

export interface DuckDbDemoStackProps extends StackProps {
  /** 0 lets the cluster pause when idle. Use 0.5 while benchmarking so a cold resume does not skew timings. */
  readonly minAcu: number;
  readonly maxAcu: number;
  readonly scheduleEnabled: boolean;
}

const JOBS = path.join(__dirname, '..', 'jobs');
const DB_NAME = 'delivery';

export class DuckDbDemoStack extends Stack {
  constructor(scope: Construct, id: string, props: DuckDbDemoStackProps) {
    super(scope, id, props);

    // ---------------------------------------------------------------- network
    // No NAT gateway. Fargate runs in public subnets with no inbound rules,
    // Aurora and Glue run in isolated subnets and reach S3 through a free gateway endpoint.
    const vpc = new ec2.Vpc(this, 'Vpc', {
      maxAzs: 2,
      natGateways: 0,
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        { name: 'data', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
      ],
      gatewayEndpoints: { S3: { service: ec2.GatewayVpcEndpointAwsService.S3 } },
    });
    const dataSubnets = { subnetType: ec2.SubnetType.PRIVATE_ISOLATED };

    const taskSg = new ec2.SecurityGroup(this, 'TaskSg', { vpc, description: 'Fargate tasks' });
    const dbSg = new ec2.SecurityGroup(this, 'DbSg', { vpc, description: 'Aurora' });
    const glueSg = new ec2.SecurityGroup(this, 'GlueSg', { vpc, description: 'Glue workers' });
    dbSg.addIngressRule(taskSg, ec2.Port.tcp(5432), 'DuckDB and SQL tasks');
    dbSg.addIngressRule(glueSg, ec2.Port.tcp(5432), 'Glue JDBC');
    glueSg.addIngressRule(glueSg, ec2.Port.allTcp(), 'Spark workers talk to each other');

    // Glue has no route to the internet here, so it needs a private path to Secrets Manager.
    vpc.addInterfaceEndpoint('SecretsEndpoint', {
      service: ec2.InterfaceVpcEndpointAwsService.SECRETS_MANAGER,
      subnets: { subnets: [vpc.isolatedSubnets[0]] },
    });

    // ---------------------------------------------------------------- storage
    const bucket = new s3.Bucket(this, 'Data', {
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ---------------------------------------------------------------- Aurora
    const engine = rds.DatabaseClusterEngine.auroraPostgres({
      version: rds.AuroraPostgresEngineVersion.of('17.11', '17'),
    });
    const cluster = new rds.DatabaseCluster(this, 'Aurora', {
      engine,
      vpc,
      vpcSubnets: dataSubnets,
      securityGroups: [dbSg],
      writer: rds.ClusterInstance.serverlessV2('writer'),
      serverlessV2MinCapacity: props.minAcu,
      serverlessV2MaxCapacity: props.maxAcu,
      defaultDatabaseName: DB_NAME,
      credentials: rds.Credentials.fromGeneratedSecret('demo_admin'),
      storageEncrypted: true,
      enableDataApi: true, // lets you run SQL from the console or a laptop without a bastion
      parameterGroup: new rds.ParameterGroup(this, 'AuroraParams', {
        engine,
        description: 'Turns on the embedded DuckDB engine',
        parameters: { 'aurora_analytics.enabled': 'true' }, // <- the switch
      }),
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const analyticsRole = new iam.Role(this, 'AuroraAnalyticsRole', {
      assumedBy: new iam.ServicePrincipal('rds.amazonaws.com'),
      description: 'Lets aurora_analytics read Parquet from the lake prefix',
    });
    const analyticsGrant = bucket.grantRead(analyticsRole, 'lake/*');
    const exportRole = new iam.Role(this, 'AuroraExportRole', {
      assumedBy: new iam.ServicePrincipal('rds.amazonaws.com'),
      description: 'Lets aws_s3.query_export_to_s3 write reports',
    });
    const exportGrant = bucket.grantPut(exportRole, 'reports/*');

    const cfnCluster = cluster.node.defaultChild as rds.CfnDBCluster;
    cfnCluster.associatedRoles = [
      { featureName: 'AuroraAnalytics', roleArn: analyticsRole.roleArn },
      { featureName: 's3Export', roleArn: exportRole.roleArn },
    ];
    analyticsGrant.applyBefore(cluster);
    exportGrant.applyBefore(cluster);

    // ---------------------------------------------------------------- Fargate
    const ecsCluster = new ecs.Cluster(this, 'Tasks', { vpc });
    const image = ecs.ContainerImage.fromAsset(JOBS, {
      file: 'container/Dockerfile',
      platform: ecrAssets.Platform.LINUX_ARM64,
    });
    const taskLogs = new logs.LogGroup(this, 'TaskLogs', {
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const task = (name: string, cpu: number, memoryLimitMiB: number, ephemeralStorageGiB?: number) => {
      const def = new ecs.FargateTaskDefinition(this, `${name}Task`, {
        cpu,
        memoryLimitMiB,
        ephemeralStorageGiB,
        runtimePlatform: {
          cpuArchitecture: ecs.CpuArchitecture.ARM64,
          operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
        },
      });
      def.addContainer('job', {
        image,
        logging: ecs.LogDrivers.awsLogs({ logGroup: taskLogs, streamPrefix: name.toLowerCase() }),
        environment: {
          AWS_REGION: this.region,
          BUCKET: bucket.bucketName,
          DB_HOST: cluster.clusterEndpoint.hostname,
          DB_NAME,
          DB_SECRET_ARN: cluster.secret!.secretArn,
          MEMORY_LIMIT: `${Math.floor((memoryLimitMiB / 1024) * 0.75 * 10) / 10}GB`,
        },
      });
      cluster.secret!.grantRead(def.taskRole);
      bucket.grantReadWrite(def.taskRole);
      return def;
    };
    const duckTask = task('Duckdb', 4096, 16384); // runs the report in DuckDB
    const sqlTask = task('Sql', 256, 512); // only sends SQL to Aurora and waits
    const seedTask = task('Seed', 8192, 32768, 60); // generates the data set, once

    // The production shape: a schedule that starts one container. Off by default.
    new scheduler.Schedule(this, 'NightlyReport', {
      description: 'Restaurant statement on DuckDB, 02:00 every night',
      schedule: scheduler.ScheduleExpression.cron({ minute: '0', hour: '2', timeZone: TimeZone.ETC_UTC }),
      enabled: props.scheduleEnabled,
      target: new targets.EcsRunFargateTask(ecsCluster, {
        taskDefinition: duckTask,
        vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
        securityGroups: [taskSg],
        assignPublicIp: true,
        retryAttempts: 2,
        maxEventAge: Duration.hours(1),
      }),
    });

    // ---------------------------------------------------------------- Glue
    const script = new s3Assets.Asset(this, 'GlueScript', { path: path.join(JOBS, 'glue/restaurant_statement.py') });
    const sql = new s3Assets.Asset(this, 'ReportSql', { path: path.join(JOBS, 'sql/restaurant_statement.sql') });

    const glueRole = new iam.Role(this, 'GlueRole', {
      assumedBy: new iam.ServicePrincipal('glue.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSGlueServiceRole')],
    });
    bucket.grantReadWrite(glueRole);
    script.grantRead(glueRole);
    sql.grantRead(glueRole);
    cluster.secret!.grantRead(glueRole);

    const connection = new glue.CfnConnection(this, 'GlueNetwork', {
      catalogId: this.account,
      connectionInput: {
        connectionType: 'NETWORK',
        physicalConnectionRequirements: {
          availabilityZone: vpc.isolatedSubnets[0].availabilityZone,
          subnetId: vpc.isolatedSubnets[0].subnetId,
          securityGroupIdList: [glueSg.securityGroupId],
        },
      },
    });

    const glueJob = new glue.CfnJob(this, 'GlueJob', {
      role: glueRole.roleArn,
      glueVersion: '6.0',
      workerType: 'G.1X',
      numberOfWorkers: 10, // what Glue gives you if you never think about it; bench/run.py also tries 2
      timeout: 30,
      maxRetries: 0,
      executionProperty: { maxConcurrentRuns: 4 },
      connections: { connections: [connection.ref] },
      command: { name: 'glueetl', pythonVersion: '3', scriptLocation: script.s3ObjectUrl },
      defaultArguments: {
        '--bucket': bucket.bucketName,
        '--sql_uri': sql.s3ObjectUrl,
        '--db_host': cluster.clusterEndpoint.hostname,
        '--db_name': DB_NAME,
        '--db_secret_arn': cluster.secret!.secretArn,
        '--source': 'aurora',
        '--enable-metrics': 'true',
        '--TempDir': `s3://${bucket.bucketName}/tmp/`,
      },
    });

    // ---------------------------------------------------------------- outputs
    const out = (key: string, value: string) => new CfnOutput(this, key, { value });
    out('BucketName', bucket.bucketName);
    out('ClusterId', cluster.clusterIdentifier);
    out('ClusterArn', cluster.clusterArn);
    out('SecretArn', cluster.secret!.secretArn);
    out('DatabaseName', DB_NAME);
    out('GlueJobName', glueJob.ref);
    out('EcsCluster', ecsCluster.clusterName);
    out('DuckdbTaskDef', duckTask.taskDefinitionArn);
    out('SqlTaskDef', sqlTask.taskDefinitionArn);
    out('SeedTaskDef', seedTask.taskDefinitionArn);
    out('TaskSubnets', vpc.publicSubnets.map((s) => s.subnetId).join(','));
    out('TaskSecurityGroup', taskSg.securityGroupId);
    out('TaskLogGroup', taskLogs.logGroupName);
  }
}
