"""Recursos simulados con moto: mismas 16 tablas (shared/tables.json), SNS, Cognito, KMS y S3.

Lo usan las pruebas (tests/conftest.py) y el arranque local (local.py). Nunca toca AWS real.
"""
from __future__ import annotations

import boto3

from shared.container import TABLES

PREFIX = "er-test-"
REGION = "us-east-1"
GROUPS = ("CLIENT", "COMPANY_OWNER", "COMPANY_ADMIN", "PLATFORM_ADMIN")


def create_resources(region: str = REGION) -> dict:
    ddb = boto3.client("dynamodb", region_name=region)
    for name, spec in TABLES.items():
        keys = [{"AttributeName": spec["hash"], "KeyType": "HASH"}]
        if spec.get("range"):
            keys.append({"AttributeName": spec["range"], "KeyType": "RANGE"})
        gsis = []
        for gname, g in spec.get("gsis", {}).items():
            gk = [{"AttributeName": g["hash"], "KeyType": "HASH"}]
            if g.get("range"):
                gk.append({"AttributeName": g["range"], "KeyType": "RANGE"})
            gsis.append({"IndexName": gname, "KeySchema": gk, "Projection": {"ProjectionType": "ALL"}})
        args = dict(TableName=PREFIX + name, KeySchema=keys, BillingMode="PAY_PER_REQUEST",
                    AttributeDefinitions=[{"AttributeName": a, "AttributeType": t} for a, t in spec["attrs"].items()])
        if gsis:
            args["GlobalSecondaryIndexes"] = gsis
        ddb.create_table(**args)
    sns = boto3.client("sns", region_name=region)
    topic = sns.create_topic(Name="er-test-confirmaciones")["TopicArn"]
    idp = boto3.client("cognito-idp", region_name=region)
    pool = idp.create_user_pool(
        PoolName="er-test",
        Policies={"PasswordPolicy": {"MinimumLength": 10, "RequireUppercase": False, "RequireLowercase": False,
                                     "RequireNumbers": False, "RequireSymbols": False}},
        Schema=[{"Name": "company_id", "AttributeDataType": "String", "Mutable": True},
                {"Name": "company_type", "AttributeDataType": "String", "Mutable": True}])["UserPool"]["Id"]
    for g in GROUPS:
        idp.create_group(UserPoolId=pool, GroupName=g)
    kms = boto3.client("kms", region_name=region)
    key = kms.create_key(Description="docs")["KeyMetadata"]["KeyId"]
    s3 = boto3.client("s3", region_name=region)
    s3.create_bucket(Bucket="er-test-media")
    return {"clients": {"dynamodb": ddb, "sns": sns, "cognito-idp": idp, "kms": kms, "s3": s3},
            "topic": topic, "pool": pool, "key": key,
            "env": {"TABLE_PREFIX": PREFIX, "SNS_TOPIC_ARN": topic, "USER_POOL_ID": pool, "DOCS_KMS_KEY_ID": key,
                    "MEDIA_BUCKET": "er-test-media", "AWS_REGION": region}}
