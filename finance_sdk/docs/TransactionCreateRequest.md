# TransactionCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** | Trimmed; 1 to 255 characters after trimming. | 
**amount** | **str** | Positive, at most 999999999.99, two decimals. A decimal string is canonical; JSON numbers are accepted but limited to JSON parser precision. | 
**transaction_type** | **str** |  | 

## Example

```python
from finance_sdk.models.transaction_create_request import TransactionCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of TransactionCreateRequest from a JSON string
transaction_create_request_instance = TransactionCreateRequest.from_json(json)
# print the JSON string representation of the object
print(TransactionCreateRequest.to_json())

# convert the object into a dict
transaction_create_request_dict = transaction_create_request_instance.to_dict()
# create an instance of TransactionCreateRequest from a dict
transaction_create_request_from_dict = TransactionCreateRequest.from_dict(transaction_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


