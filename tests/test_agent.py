import unittest
from unittest.mock import patch, MagicMock
import datetime
import main

class TestSentryPay(unittest.TestCase):

    @patch('main.fetch_emails')
    @patch('main.analyze_with_gemini')
    @patch('main.send_telegram')
    def test_bill_due_in_3_days(self, mock_send_telegram, mock_analyze, mock_fetch):
        # Setup
        today = datetime.date.today()
        due_date = today + datetime.timedelta(days=3)
        due_date_str = due_date.strftime('%Y-%m-%d')

        mock_fetch.return_value = ["Sample Email Body"]

        mock_analyze.return_value = {
            'biller': 'Electric Company',
            'amount': '$120.00',
            'due_date': due_date_str,
            'payment_link': 'http://pay.com'
        }

        # Execute
        print(f"\nTesting bill due on {due_date_str} (Target is 3 days from today)")
        main.main()

        # Verify
        mock_send_telegram.assert_called_once()
        args, _ = mock_send_telegram.call_args
        message = args[0]
        self.assertIn("Electric Company", message)
        self.assertIn("$120.00", message)
        self.assertIn(due_date_str, message)
        self.assertIn("http://pay.com", message)
        print("Test passed: Notification sent for bill due in 3 days.")

    @patch('main.fetch_emails')
    @patch('main.analyze_with_gemini')
    @patch('main.send_telegram')
    def test_bill_not_due_in_3_days(self, mock_send_telegram, mock_analyze, mock_fetch):
        # Setup
        today = datetime.date.today()
        due_date = today + datetime.timedelta(days=5) # 5 days away
        due_date_str = due_date.strftime('%Y-%m-%d')

        mock_fetch.return_value = ["Sample Email Body"]

        mock_analyze.return_value = {
            'biller': 'Water Company',
            'amount': '$50.00',
            'due_date': due_date_str,
            'payment_link': None
        }

        # Execute
        print(f"\nTesting bill due on {due_date_str} (Target is 3 days from today)")
        main.main()

        # Verify
        mock_send_telegram.assert_not_called()
        print("Test passed: No notification for bill due in 5 days.")

if __name__ == '__main__':
    unittest.main()
