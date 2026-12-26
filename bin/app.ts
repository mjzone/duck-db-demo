import { App, Tags } from 'aws-cdk-lib';
import { DuckDbDemoStack } from '../lib/duck-db-demo-stack';

const app = new App();
const stack = new DuckDbDemoStack(app, 'DuckDbDemo', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  minAcu: Number(app.node.tryGetContext('minAcu')),
  maxAcu: Number(app.node.tryGetContext('maxAcu')),
  scheduleEnabled: String(app.node.tryGetContext('scheduleEnabled')) === 'true',
});
Tags.of(stack).add('project', 'duck-db-demo');
