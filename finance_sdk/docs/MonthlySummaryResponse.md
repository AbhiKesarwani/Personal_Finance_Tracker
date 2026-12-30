# MonthlySummaryResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**months** | [**List[MonthSummary]**](MonthSummary.md) |  | 

## Example

```python
from finance_sdk.models.monthly_summary_response import MonthlySummaryResponse

# TODO update the JSON string below
json = "{}"
# create an instance of MonthlySummaryResponse from a JSON string
monthly_summary_response_instance = MonthlySummaryResponse.from_json(json)
# print the JSON string representation of the object
print(MonthlySummaryResponse.to_json())

# convert the object into a dict
monthly_summary_response_dict = monthly_summary_response_instance.to_dict()
# create an instance of MonthlySummaryResponse from a dict
monthly_summary_response_from_dict = MonthlySummaryResponse.from_dict(monthly_summary_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


