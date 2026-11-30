import unittest

from custom_components.tuya_ble.tesla_laser_session import LaserSession


class SessionTest(unittest.TestCase):
    def test_unknown_and_factory_timeout(self):
        session = LaserSession()
        self.assertIsNone(session.state(0))
        self.assertIsNone(session.remaining(0))
        session.start(100)
        self.assertTrue(session.state(399.9))
        self.assertAlmostEqual(session.remaining(250), 150)
        self.assertFalse(session.state(400))
        self.assertEqual(session.remaining(900), 0)

    def test_new_mode_restarts_timer(self):
        session = LaserSession()
        session.start(0)
        session.start(250)
        self.assertTrue(session.state(300))
        self.assertFalse(session.state(550))

    def test_stop_and_disconnect_invalidate(self):
        session = LaserSession()
        session.start(0)
        session.stop()
        self.assertFalse(session.state(1))
        session.invalidate()
        self.assertIsNone(session.state(2))


if __name__ == '__main__':
    unittest.main()
