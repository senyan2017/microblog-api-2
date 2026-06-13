from datetime import timedelta
from api.app import db
from api.dates import naive_utcnow
from api.models import User, Post
from tests.base_test_case import BaseTestCase, TestConfigWithAuth


class BookmarkTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        # Create a second user and some posts for testing
        self.user2 = User(username='susan', email='susan@example.com',
                          password='dog')
        db.session.add(self.user2)
        db.session.commit()
        now = naive_utcnow()
        self.post1 = Post(text='Post one', author=self.user2,
                          timestamp=now - timedelta(minutes=2))
        self.post2 = Post(text='Post two', author=self.user2,
                          timestamp=now - timedelta(minutes=1))
        self.post3 = Post(text='Post three', author=self.user2,
                          timestamp=now)
        db.session.add_all([self.post1, self.post2, self.post3])
        db.session.commit()

    def test_bookmark_post(self):
        # Bookmark a post
        rv = self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 204

        # Check that it appears in the bookmarks list
        rv = self.client.get('/api/me/bookmarks')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 1
        assert rv.json['data'][0]['id'] == self.post1.id
        assert rv.json['data'][0]['bookmarked'] is True

    def test_bookmark_already_bookmarked(self):
        # Bookmark once
        rv = self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 204

        # Try to bookmark again — should be 409
        rv = self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 409

    def test_bookmark_nonexistent_post(self):
        rv = self.client.post('/api/me/bookmarks/9999')
        assert rv.status_code == 404

    def test_unbookmark_post(self):
        # Bookmark first
        rv = self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 204

        # Unbookmark
        rv = self.client.delete(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 204

        # Verify it's gone
        rv = self.client.get('/api/me/bookmarks')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 0

    def test_unbookmark_not_bookmarked(self):
        # Unbookmark a post that was never bookmarked — should be 409
        rv = self.client.delete(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 409

    def test_unbookmark_nonexistent_post(self):
        rv = self.client.delete('/api/me/bookmarks/9999')
        assert rv.status_code == 404

    def test_is_bookmarked(self):
        # Not bookmarked yet — 404
        rv = self.client.get(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 404

        # Bookmark it
        rv = self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 204

        # Now it should return 204
        rv = self.client.get(f'/api/me/bookmarks/{self.post1.id}')
        assert rv.status_code == 204

    def test_is_bookmarked_nonexistent_post(self):
        rv = self.client.get('/api/me/bookmarks/9999')
        assert rv.status_code == 404

    def test_bookmarks_list_ordering(self):
        # Bookmark posts in a different order than their timestamps
        self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        self.client.post(f'/api/me/bookmarks/{self.post3.id}')
        self.client.post(f'/api/me/bookmarks/{self.post2.id}')

        rv = self.client.get('/api/me/bookmarks')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 3
        # Should be ordered by timestamp descending
        assert rv.json['data'][0]['id'] == self.post3.id
        assert rv.json['data'][1]['id'] == self.post2.id
        assert rv.json['data'][2]['id'] == self.post1.id

    def test_bookmarks_list_pagination(self):
        # Bookmark all 3 posts
        for p in [self.post1, self.post2, self.post3]:
            self.client.post(f'/api/me/bookmarks/{p.id}')

        # Request with limit=2
        rv = self.client.get('/api/me/bookmarks?limit=2')
        assert rv.status_code == 200
        assert rv.json['pagination']['count'] == 2
        assert rv.json['pagination']['total'] == 3
        assert rv.json['pagination']['limit'] == 2
        assert rv.json['pagination']['offset'] == 0

        # Request second page
        rv = self.client.get('/api/me/bookmarks?limit=2&offset=2')
        assert rv.status_code == 200
        assert rv.json['pagination']['count'] == 1
        assert rv.json['pagination']['total'] == 3

    def test_post_detail_includes_bookmarked_field(self):
        # Before bookmarking
        rv = self.client.get(f'/api/posts/{self.post1.id}')
        assert rv.status_code == 200
        assert rv.json['bookmarked'] is False

        # After bookmarking
        self.client.post(f'/api/me/bookmarks/{self.post1.id}')
        rv = self.client.get(f'/api/posts/{self.post1.id}')
        assert rv.status_code == 200
        assert rv.json['bookmarked'] is True

    def test_post_list_includes_bookmarked_field(self):
        self.client.post(f'/api/me/bookmarks/{self.post2.id}')

        rv = self.client.get('/api/posts')
        assert rv.status_code == 200
        for item in rv.json['data']:
            if item['id'] == self.post2.id:
                assert item['bookmarked'] is True
            else:
                assert item['bookmarked'] is False

    def test_feed_includes_bookmarked_field(self):
        user1 = db.session.get(User, 1)
        user1.follow(self.user2)
        db.session.commit()

        self.client.post(f'/api/me/bookmarks/{self.post1.id}')

        rv = self.client.get('/api/feed')
        assert rv.status_code == 200
        for item in rv.json['data']:
            if item['id'] == self.post1.id:
                assert item['bookmarked'] is True
            else:
                assert item['bookmarked'] is False


class BookmarkIsolationTests(BaseTestCase):
    """Tests that require real authentication to verify user isolation."""
    config = TestConfigWithAuth

    def setUp(self):
        super().setUp()
        self.user2 = User(username='susan', email='susan@example.com',
                          password='dog')
        db.session.add(self.user2)
        db.session.commit()
        now = naive_utcnow()
        self.post1 = Post(text='Post one', author=self.user2,
                          timestamp=now)
        db.session.add(self.post1)
        db.session.commit()

    def test_bookmark_isolation_between_users(self):
        """User A bookmarking should not affect User B's view."""
        # Login as test user and bookmark post1
        rv = self.client.post('/api/tokens', auth=(
            'test@example.com', 'foo'))
        assert rv.status_code == 200
        test_token = rv.json['access_token']
        test_headers = {'Authorization': f'Bearer {test_token}'}

        rv = self.client.post(f'/api/me/bookmarks/{self.post1.id}',
                              headers=test_headers)
        assert rv.status_code == 204

        # Login as susan
        rv = self.client.post('/api/tokens', auth=(
            'susan@example.com', 'dog'))
        assert rv.status_code == 200
        susan_token = rv.json['access_token']
        susan_headers = {'Authorization': f'Bearer {susan_token}'}

        # susan should NOT see post1 as bookmarked
        rv = self.client.get(f'/api/posts/{self.post1.id}',
                             headers=susan_headers)
        assert rv.status_code == 200
        assert rv.json['bookmarked'] is False

        # susan's bookmarks list should be empty
        rv = self.client.get('/api/me/bookmarks', headers=susan_headers)
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 0
