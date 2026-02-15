import unittest
from unittest.mock import patch, MagicMock
import datetime
import os
import main

class TestRybotTestMode(unittest.TestCase):

    @patch('main.fetch_emails')
    @patch('main.analyze_with_gemini')
    @patch('main.send_telegram')
    def test_test_mode_bypasses_date_check(self, mock_send_telegram, mock_analyze, mock_fetch):
        # Setup
        today = datetime.date.today()
        # Bill due in 5 days (normally would be skipped)
        due_date = today + datetime.timedelta(days=5)
        due_date_str = due_date.strftime('%Y-%m-%d')

        mock_fetch.return_value = ["Sample Email Body"]

        mock_analyze.return_value = {
            'biller': 'Test Company',
            'amount': '$99.99',
            'due_date': due_date_str
        }

        # Enable Test Mode
        os.environ['RYBOT_TEST_MODE'] = 'true'

        # Execute
        print(f"\nTesting Test Mode with bill due on {due_date_str}")
        main.main()

        # Verify
        mock_send_telegram.assert_called_once()
        args, _ = mock_send_telegram.call_args
        message = args[0]
        self.assertIn("[TEST MODE]", message)
        self.assertIn("Test Company", message)
        self.assertIn(due_date_str, message)
        print("Test passed: Notification sent with [TEST MODE] prefix despite due date mismatch.")

        # Cleanup
        del os.environ['RYBOT_TEST_MODE']

if __name__ == '__main__':
    unittest.main()
