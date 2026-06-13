from datetime import timedelta
from api.app import db
from api.dates import naive_utcnow
from api.models import User, Post
from tests.base_test_case import BaseTestCase


class FavoriteTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        # with auth disabled the logged in user is user id=1 ('test')
        author = User(username='susan', email='susan@example.com',
                      password='dog')
        db.session.add(author)
        db.session.commit()
        now = naive_utcnow()
        post1 = Post(text='Post 1', author=author,
                     timestamp=now - timedelta(minutes=2))
        post2 = Post(text='Post 2', author=author,
                     timestamp=now - timedelta(minutes=1))
        db.session.add_all([post1, post2])
        db.session.commit()
        self.post1_id = post1.id
        self.post2_id = post2.id

    def test_favorite_unfavorite(self):
        # favorites list starts empty
        rv = self.client.get('/api/me/favorites')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 0
        assert rv.json['data'] == []

        # a post that has not been favorited yet is reported as not a favorite
        rv = self.client.get(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 404

        # the post detail also reports is_favorite as False
        rv = self.client.get(f'/api/posts/{self.post1_id}')
        assert rv.status_code == 200
        assert rv.json['is_favorite'] is False

        # favorite the post
        rv = self.client.post(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 204

        # checking the favorite now succeeds
        rv = self.client.get(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 204

        # favoriting the same post again is a no-op conflict, not a 500
        rv = self.client.post(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 409

        # the post detail now reports is_favorite as True
        rv = self.client.get(f'/api/posts/{self.post1_id}')
        assert rv.status_code == 200
        assert rv.json['is_favorite'] is True

        # the favorites list contains the post with the favorite flag set
        rv = self.client.get('/api/me/favorites')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 1
        assert rv.json['data'][0]['text'] == 'Post 1'
        assert rv.json['data'][0]['is_favorite'] is True

        # the general post list reflects favorite state per post
        rv = self.client.get('/api/posts')
        assert rv.status_code == 200
        fav_map = {p['id']: p['is_favorite'] for p in rv.json['data']}
        assert fav_map[self.post1_id] is True
        assert fav_map[self.post2_id] is False

        # unfavorite the post
        rv = self.client.delete(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 204

        # unfavoriting a post that is not favorited is a no-op conflict
        rv = self.client.delete(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 409

        # the favorites list is empty again
        rv = self.client.get('/api/me/favorites')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 0
        assert rv.json['data'] == []

    def test_favorite_missing_post(self):
        # operating on a post that does not exist returns 404, not 500
        rv = self.client.get('/api/me/favorites/999')
        assert rv.status_code == 404

        rv = self.client.post('/api/me/favorites/999')
        assert rv.status_code == 404

        rv = self.client.delete('/api/me/favorites/999')
        assert rv.status_code == 404

    def test_favorites_ordering_and_pagination(self):
        # favorite both posts
        rv = self.client.post(f'/api/me/favorites/{self.post1_id}')
        assert rv.status_code == 204
        rv = self.client.post(f'/api/me/favorites/{self.post2_id}')
        assert rv.status_code == 204

        # list is ordered newest first, like the regular post lists
        rv = self.client.get('/api/me/favorites')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 2
        assert rv.json['data'][0]['text'] == 'Post 2'
        assert rv.json['data'][1]['text'] == 'Post 1'

        # pagination is honored and not silently disabled
        rv = self.client.get('/api/me/favorites?limit=1')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 2
        assert rv.json['pagination']['limit'] == 1
        assert rv.json['pagination']['count'] == 1
        assert len(rv.json['data']) == 1
        assert rv.json['data'][0]['text'] == 'Post 2'

    def test_favorites_are_per_user(self):
        # the author favorites their own first post directly via the model
        author = db.session.scalar(
            User.select().filter_by(username='susan'))
        post1 = db.session.get(Post, self.post1_id)
        author.favorite(post1)
        db.session.commit()

        # the logged in user ('test') has no favorites of their own
        rv = self.client.get('/api/me/favorites')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 0

        # and sees is_favorite False even though another user favorited it
        rv = self.client.get(f'/api/posts/{self.post1_id}')
        assert rv.status_code == 200
        assert rv.json['is_favorite'] is False

    def test_delete_favorited_post(self):
        # deleting a post that is currently favorited must not error out and
        # the post must drop out of the favorites list afterwards
        me = db.session.get(User, 1)
        own_post = Post(text='Mine', author=me)
        db.session.add(own_post)
        db.session.commit()
        pid = own_post.id

        rv = self.client.post(f'/api/me/favorites/{pid}')
        assert rv.status_code == 204

        rv = self.client.delete(f'/api/posts/{pid}')
        assert rv.status_code == 204

        rv = self.client.get('/api/me/favorites')
        assert rv.status_code == 200
        assert rv.json['pagination']['total'] == 0
        assert rv.json['data'] == []
