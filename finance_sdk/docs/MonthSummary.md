# MonthSummary


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**month** | **str** |  | 
**total_income** | **str** |  | 
**total_expenses** | **str** |  | 
**net_balance** | **str** |  | 
**categories** | [**List[CategoryTotal]**](CategoryTotal.md) |  | 

## Example

```python
from finance_sdk.models.month_summary import MonthSummary

# TODO update the JSON string below
json = "{}"
# create an instance of MonthSummary from a JSON string
month_summary_instance = MonthSummary.from_json(json)
# print the JSON string representation of the object
print(MonthSummary.to_json())

# convert the object into a dict
month_summary_dict = month_summary_instance.to_dict()
# create an instance of MonthSummary from a dict
month_summary_from_dict = MonthSummary.from_dict(month_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


