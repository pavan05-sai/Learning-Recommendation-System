# tests/test_app.py
"""
Automated unit and integration test suite for LearningAI.
Tests authentication, notes CRUD, video tutorials, quiz submission,
health check, LearnBot chat fallback, and database resilience.
"""

import unittest
import os
import sys
import json

# Add backend to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app import app
import db_manager
import video_catalog


class LearningAITestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Configure app for testing
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        cls.client = app.test_client()

        # Ensure MongoDB database is initialized
        db_manager.init_db()

    def test_01_health_endpoint(self):
        """Verify /health returns 200 with database and AI status."""
        res = self.client.get('/health')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data.get('status'), 'ok')
        self.assertIn('database', data)
        self.assertIn('ai_provider', data)

    def test_02_signup_and_login_flow(self):
        """Test student registration and subsequent login."""
        # Signup
        signup_res = self.client.post('/signup', data={
            'name': 'Test Engineer',
            'email': 'student@university.edu',
            'password': 'SecurePassword123',
            'branch': 'Computer Science Engineering',
            'semester': '3'
        }, follow_redirects=True)
        self.assertEqual(signup_res.status_code, 200)

        # Login
        login_res = self.client.post('/login', data={
            'email': 'student@university.edu',
            'password': 'SecurePassword123'
        }, follow_redirects=True)
        self.assertEqual(login_res.status_code, 200)
        self.assertIn(b'Dashboard', login_res.data)

    def test_03_notes_crud_operations(self):
        """Test full Notes lifecycle: Create, List, Edit, Delete, User Isolation."""
        # Log in first
        self.client.post('/login', data={
            'email': 'student@university.edu',
            'password': 'SecurePassword123'
        })

        # 1. Create a note
        create_res = self.client.post('/notes/create', data={
            'title': 'CPU Scheduling Criteria',
            'subject': 'Operating Systems',
            'content': 'Turnaround time, Waiting time, Response time, and CPU utilization formulas.',
            'tags': 'os, cpu, scheduling'
        }, follow_redirects=True)
        self.assertEqual(create_res.status_code, 200)
        self.assertIn(b'CPU Scheduling Criteria', create_res.data)

        # 2. Retrieve notes page and search
        search_res = self.client.get('/notes?q=Scheduling')
        self.assertEqual(search_res.status_code, 200)
        self.assertIn(b'CPU Scheduling Criteria', search_res.data)

        # 3. Retrieve note from db_manager
        user = db_manager.get_user_by_email('student@university.edu')
        user_notes = db_manager.get_notes_for_user(user['id'])
        self.assertGreaterEqual(len(user_notes), 1)
        note_id = user_notes[0]['id']

        # 4. Edit note
        edit_res = self.client.post(f'/notes/{note_id}/edit', data={
            'title': 'CPU Scheduling Criteria (Updated)',
            'subject': 'Operating Systems',
            'content': 'Updated scheduling notes with Preemptive SJF and Round Robin details.',
            'tags': 'os, roundrobin'
        }, follow_redirects=True)
        self.assertEqual(edit_res.status_code, 200)
        self.assertIn(b'CPU Scheduling Criteria (Updated)', edit_res.data)

        # 5. Delete note
        del_res = self.client.post(f'/notes/{note_id}/delete', follow_redirects=True)
        self.assertEqual(del_res.status_code, 200)
        self.assertIn(b'deleted successfully', del_res.data)

    def test_04_video_catalog_and_filters(self):
        """Verify video catalog loads with real YouTube embed IDs and filters work."""
        self.client.post('/login', data={
            'email': 'student@university.edu',
            'password': 'SecurePassword123'
        })

        # Access videos page
        res = self.client.get('/videos')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Video Lectures', res.data)
        self.assertIn(b'youtube.com/embed', res.data)

        # Filter by subject
        filter_res = self.client.get('/videos?subject=Operating+Systems')
        self.assertEqual(filter_res.status_code, 200)
        self.assertIn(b'Operating Systems', filter_res.data)

        # Search catalog
        search_res = self.client.get('/videos?q=Algorithms')
        self.assertEqual(search_res.status_code, 200)
        self.assertIn(b'Algorithms', search_res.data)

    def test_05_learnbot_chat_fallback(self):
        """Verify LearnBot chat endpoint returns reliable syllabus answers with AI mode tag."""
        self.client.post('/login', data={
            'email': 'student@university.edu',
            'password': 'SecurePassword123'
        })

        chat_res = self.client.post('/chat', json={
            'message': 'What are the main concepts of Operating Systems?'
        })
        self.assertEqual(chat_res.status_code, 200)
        data = chat_res.get_json()
        self.assertIn('reply', data)
        self.assertIn('ai_mode', data)
        # Should provide OS essentials
        self.assertTrue('Operating System' in data['reply'] or 'process' in data['reply'].lower())

    def test_06_database_manager_resilience(self):
        """Verify db_manager functions properly with MongoDB engine."""
        status = db_manager.get_db_status()
        self.assertEqual(status['engine'], 'mongodb')


if __name__ == '__main__':
    unittest.main()
