#!/usr/bin/env python
"""Use the generated FinTrack SDK: create, list, summarise, reclassify and delete.

WARNING: this creates two synthetic transactions on the selected server and then deletes
them. It only ever deletes what this run created.

    python -m pip install ./finance_sdk
    python main.py                                      # in another terminal
    python examples/sdk_example.py                      # http://localhost:8000
    python examples/sdk_example.py --host http://127.0.0.1:8001
"""

import argparse
import sys
import uuid

from finance_sdk import ApiClient, Configuration, TransactionCreateRequest
from finance_sdk.api.transactions_api import TransactionsApi
from finance_sdk.exceptions import ApiException, ConflictException
from finance_sdk.models.reclassify_request import ReclassifyRequest


def run(api: TransactionsApi, created: list[int]) -> None:
    run_id = uuid.uuid4().hex[:8]  # unique descriptions, so repeated runs are not duplicates

    def create(description: str, amount: str, kind: str):
        transaction = api.create_transaction(TransactionCreateRequest(
            description=f"{description} (SDK example {run_id})",
            amount=amount,  # money is a decimal string, never a float
            transaction_type=kind))
        created.append(transaction.id)
        print(f"created #{transaction.id}: {transaction.transaction_type} {transaction.amount} "
              f"-> {transaction.category}")
        return transaction

    ride = create("Uber ride", "350.25", "expense")
    create("Monthly salary", "50000.00", "income")

    month = ride.timestamp.strftime("%Y-%m")  # timestamps are timezone-aware UTC datetimes
    print(f"{len(api.list_transactions(month=month))} transaction(s) in {month}")

    for totals in api.get_summary(month=month).months:
        print(f"{totals.month}: income {totals.total_income}, expenses {totals.total_expenses}, "
              f"net {totals.net_balance}")

    moved = api.reclassify_transaction(ride.id, ReclassifyRequest(category="Travel"))
    print(f"reclassified #{moved.id} to {moved.category} (auto_tagged={moved.auto_tagged})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=None, help="API base URL (default: http://localhost:8000)")
    args = parser.parse_args()
    # retries=False: urllib3 would otherwise resend a delete on its own after "database busy".
    configuration = Configuration(host=args.host, retries=False)
    print(f"Server: {configuration.host} (synthetic transactions are created, then deleted)")

    status = 0
    with ApiClient(configuration) as client:
        api = TransactionsApi(client)
        created: list[int] = []
        try:
            run(api, created)
        except ConflictException as error:
            # The existing transaction is not ours, so it is left alone.
            print(f"duplicate of #{error.data.details['existing_id']}: {error.data.message}", file=sys.stderr)
            status = 1
        except ApiException as error:
            print(f"API error {error.status}: {error.data.code if error.data else error.reason}", file=sys.stderr)
            status = 1
        except Exception as error:  # e.g. no server at that address
            print(f"request failed: {type(error).__name__}: {error}", file=sys.stderr)
            status = 1
        finally:
            for transaction_id in created:
                try:
                    api.delete_transaction(transaction_id)
                    print(f"deleted #{transaction_id}")
                except Exception as error:
                    print(f"could not delete #{transaction_id}: {type(error).__name__}", file=sys.stderr)
                    status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
