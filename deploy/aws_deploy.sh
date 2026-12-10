#!/usr/bin/env bash
# Build the image, push it to Amazon ECR, and run the API on AWS App Runner.
# Needs: AWS CLI v2 configured, an RDS Postgres reachable by App Runner, and these env vars:
#   AWS_REGION, AWS_ACCOUNT_ID, POSTGRES_HOST, POSTGRES_PASSWORD, ANTHROPIC_API_KEY
set -euo pipefail
REPO=sovereign-liability-mapper
IMAGE="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$REPO:latest"
aws ecr describe-repositories --repository-names "$REPO" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "$REPO" >/dev/null
aws ecr get-login-password | docker login --username AWS --password-stdin \
  "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
docker build -t "$IMAGE" .
docker push "$IMAGE"
aws apprunner create-service --service-name "$REPO" --source-configuration "{
  \"ImageRepository\": {\"ImageIdentifier\": \"$IMAGE\", \"ImageRepositoryType\": \"ECR\",
    \"ImageConfiguration\": {\"Port\": \"8000\", \"RuntimeEnvironmentVariables\": {
      \"POSTGRES_HOST\": \"$POSTGRES_HOST\", \"POSTGRES_PASSWORD\": \"$POSTGRES_PASSWORD\",
      \"ANTHROPIC_API_KEY\": \"$ANTHROPIC_API_KEY\"}}},
  \"AutoDeploymentsEnabled\": false,
  \"AuthenticationConfiguration\": {\"AccessRoleArn\": \"arn:aws:iam::$AWS_ACCOUNT_ID:role/AppRunnerECRAccessRole\"}}"
