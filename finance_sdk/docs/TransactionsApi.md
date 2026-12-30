# finance_sdk.TransactionsApi

All URIs are relative to *http://localhost:8000*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_transaction**](TransactionsApi.md#create_transaction) | **POST** /transactions/ | Record a transaction
[**delete_transaction**](TransactionsApi.md#delete_transaction) | **DELETE** /transactions/{transaction_id} | Delete a transaction
[**get_summary**](TransactionsApi.md#get_summary) | **GET** /transactions/summary | Monthly totals per category
[**list_transactions**](TransactionsApi.md#list_transactions) | **GET** /transactions/ | List transactions, newest first
[**reclassify_transaction**](TransactionsApi.md#reclassify_transaction) | **PATCH** /transactions/{transaction_id}/reclassify | Correct the category


# **create_transaction**
> TransactionResponse create_transaction(transaction_create_request)

Record a transaction

### Example


```python
import finance_sdk
from finance_sdk.models.transaction_create_request import TransactionCreateRequest
from finance_sdk.models.transaction_response import TransactionResponse
from finance_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost:8000
# See configuration.py for a list of all supported configuration parameters.
configuration = finance_sdk.Configuration(
    host = "http://localhost:8000"
)


# Enter a context with an instance of the API client
with finance_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = finance_sdk.TransactionsApi(api_client)
    transaction_create_request = finance_sdk.TransactionCreateRequest() # TransactionCreateRequest | 

    try:
        # Record a transaction
        api_response = api_instance.create_transaction(transaction_create_request)
        print("The response of TransactionsApi->create_transaction:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling TransactionsApi->create_transaction: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **transaction_create_request** | [**TransactionCreateRequest**](TransactionCreateRequest.md)|  | 

### Return type

[**TransactionResponse**](TransactionResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**409** | Conflict |  -  |
**422** | Unprocessable Entity |  -  |
**500** | Internal Server Error |  -  |
**503** | Service Unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_transaction**
> delete_transaction(transaction_id)

Delete a transaction

### Example


```python
import finance_sdk
from finance_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost:8000
# See configuration.py for a list of all supported configuration parameters.
configuration = finance_sdk.Configuration(
    host = "http://localhost:8000"
)


# Enter a context with an instance of the API client
with finance_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = finance_sdk.TransactionsApi(api_client)
    transaction_id = 56 # int | 

    try:
        # Delete a transaction
        api_instance.delete_transaction(transaction_id)
    except Exception as e:
        print("Exception when calling TransactionsApi->delete_transaction: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **transaction_id** | **int**|  | 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Successful Response |  -  |
**404** | Not Found |  -  |
**422** | Unprocessable Entity |  -  |
**500** | Internal Server Error |  -  |
**503** | Service Unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_summary**
> MonthlySummaryResponse get_summary(month=month)

Monthly totals per category

### Example


```python
import finance_sdk
from finance_sdk.models.monthly_summary_response import MonthlySummaryResponse
from finance_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost:8000
# See configuration.py for a list of all supported configuration parameters.
configuration = finance_sdk.Configuration(
    host = "http://localhost:8000"
)


# Enter a context with an instance of the API client
with finance_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = finance_sdk.TransactionsApi(api_client)
    month = 'month_example' # str | UTC month, YYYY-MM (optional)

    try:
        # Monthly totals per category
        api_response = api_instance.get_summary(month=month)
        print("The response of TransactionsApi->get_summary:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling TransactionsApi->get_summary: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **month** | **str**| UTC month, YYYY-MM | [optional] 

### Return type

[**MonthlySummaryResponse**](MonthlySummaryResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Unprocessable Entity |  -  |
**500** | Internal Server Error |  -  |
**503** | Service Unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_transactions**
> List[TransactionResponse] list_transactions(month=month, transaction_type=transaction_type, category=category)

List transactions, newest first

### Example


```python
import finance_sdk
from finance_sdk.models.transaction_response import TransactionResponse
from finance_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost:8000
# See configuration.py for a list of all supported configuration parameters.
configuration = finance_sdk.Configuration(
    host = "http://localhost:8000"
)


# Enter a context with an instance of the API client
with finance_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = finance_sdk.TransactionsApi(api_client)
    month = 'month_example' # str | UTC month, YYYY-MM (optional)
    transaction_type = 'transaction_type_example' # str |  (optional)
    category = 'category_example' # str |  (optional)

    try:
        # List transactions, newest first
        api_response = api_instance.list_transactions(month=month, transaction_type=transaction_type, category=category)
        print("The response of TransactionsApi->list_transactions:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling TransactionsApi->list_transactions: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **month** | **str**| UTC month, YYYY-MM | [optional] 
 **transaction_type** | **str**|  | [optional] 
 **category** | **str**|  | [optional] 

### Return type

[**List[TransactionResponse]**](TransactionResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Unprocessable Entity |  -  |
**500** | Internal Server Error |  -  |
**503** | Service Unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **reclassify_transaction**
> TransactionResponse reclassify_transaction(transaction_id, reclassify_request)

Correct the category

### Example


```python
import finance_sdk
from finance_sdk.models.reclassify_request import ReclassifyRequest
from finance_sdk.models.transaction_response import TransactionResponse
from finance_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost:8000
# See configuration.py for a list of all supported configuration parameters.
configuration = finance_sdk.Configuration(
    host = "http://localhost:8000"
)


# Enter a context with an instance of the API client
with finance_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = finance_sdk.TransactionsApi(api_client)
    transaction_id = 56 # int | 
    reclassify_request = finance_sdk.ReclassifyRequest() # ReclassifyRequest | 

    try:
        # Correct the category
        api_response = api_instance.reclassify_transaction(transaction_id, reclassify_request)
        print("The response of TransactionsApi->reclassify_transaction:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling TransactionsApi->reclassify_transaction: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **transaction_id** | **int**|  | 
 **reclassify_request** | [**ReclassifyRequest**](ReclassifyRequest.md)|  | 

### Return type

[**TransactionResponse**](TransactionResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**404** | Not Found |  -  |
**422** | Unprocessable Entity |  -  |
**500** | Internal Server Error |  -  |
**503** | Service Unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

