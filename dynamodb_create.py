import boto3
from botocore.exceptions import ClientError

region = 'ap-south-1'

# Low‑level clients
dynamodb = boto3.resource('dynamodb', region_name=region)
dynamodb_client = boto3.client('dynamodb', region_name=region)


def create_table(client, table_name, key_schema, attr_defs, billing_mode='PAY_PER_REQUEST'):
    """Create a DynamoDB table."""
    client.create_table(
        TableName=table_name,
        KeySchema=key_schema,
        AttributeDefinitions=attr_defs,
        BillingMode=billing_mode
    )


def create_index(client, table_name, index_name, key_schema, sort_key, projection_type='ALL'):
    """Create an index on a DynamoDB table."""
    client.index_create(
        TableName=table_name,
        IndexName=index_name,
        KeySchema=key_schema,
        ValueSpecification={'ProjectionType': projection_type},
        SortKey=sort_key
    )


def create_users():
    create_table(dynamodb_client,
                 'QuantileUsers',
                 [{'AttributeName': 'email', 'KeyType': 'HASH'}],
                 [{'AttributeName': 'user_id', 'AttributeType': 'S'},
                  {'AttributeName': 'email', 'AttributeType': 'S'}])
    # no index required


def create_students():
    create_table(dynamodb_client,
                 'QuantileStudents',
                 [{'AttributeName': 'student_id', 'KeyType': 'HASH'}],
                 [{'AttributeName': 'student_id', 'AttributeType': 'S'}])
    create_index(dynamodb_client,
                 'QuantileStudents',
                 'by_semester',
                 [{'AttributeName': 'semester_id', 'KeyType': 'HASH'}],   # no sort key → empty list
                 'ALL')


def create_academic_records():
    create_table(dynamodb_client,
                 'QuantileAcademicRecords',
                 [{'AttributeName': 'student_id', 'KeyType': 'HASH'},
                  {'AttributeName': 'record_key', 'KeyType': 'RANGE'}],
                 [{'AttributeName': 'student_id', 'AttributeType': 'S'},
                  {'AttributeName': 'record_key', 'AttributeType': 'S'}])
    # no index required


def create_risk_snapshots():
    create_table(dynamodb_client,
                 'QuantileRiskSnapshots',
                 [{'AttributeName': 'student_id', 'KeyType': 'HASH'},
                  {'AttributeName': 'fortnight', 'KeyType': 'RANGE'}],
                 [{'AttributeName': 'student_id', 'AttributeType': 'S'},
                  {'AttributeName': 'fortnight', 'AttributeType': 'N'}])
    create_index(dynamodb_client,
                 'QuantileRiskSnapshots',
                 'by_cohort',
                 [{'AttributeName': 'cohort_key', 'KeyType': 'HASH'},
                  {'AttributeName': 'rank_key', 'KeyType': 'RANGE'}],   # sort key = rank_key
                 'ALL')


def create_operational_state():
    create_table(dynamodb_client,
                 'QuantileOperationalState',
                 [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                  {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
                 [{'AttributeName': 'pk', 'AttributeType': 'S'},
                  {'AttributeName': 'sk', 'AttributeType': 'S'}])


if __name__ == '__main__':
    create_users()
    create_students()
    create_academic_records()
    create_risk_snapshots()
    create_operational_state()