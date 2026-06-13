from flask import Blueprint, abort
from apifairy import authenticate, body, response, other_responses

from api import db
from api.models import User, Post
from api.schemas import PostSchema
from api.auth import token_auth
from api.decorators import paginated_response
from api.schemas import DateTimePaginationSchema, EmptySchema

posts = Blueprint('posts', __name__)
post_schema = PostSchema()
posts_schema = PostSchema(many=True)
update_post_schema = PostSchema(partial=True)


@posts.route('/posts', methods=['POST'])
@authenticate(token_auth)
@body(post_schema)
@response(post_schema, 201)
def new(args):
    """Create a new post"""
    user = token_auth.current_user()
    post = Post(author=user, **args)
    db.session.add(post)
    db.session.commit()
    return post


@posts.route('/posts/<int:id>', methods=['GET'])
@authenticate(token_auth)
@response(post_schema)
@other_responses({404: 'Post not found'})
def get(id):
    """Retrieve a post by id"""
    return db.session.get(Post, id) or abort(404)


@posts.route('/posts', methods=['GET'])
@authenticate(token_auth)
@paginated_response(posts_schema, order_by=Post.timestamp,
                    order_direction='desc',
                    pagination_schema=DateTimePaginationSchema)
def all():
    """Retrieve all posts"""
    return Post.select()


@posts.route('/users/<int:id>/posts', methods=['GET'])
@authenticate(token_auth)
@paginated_response(posts_schema, order_by=Post.timestamp,
                    order_direction='desc',
                    pagination_schema=DateTimePaginationSchema)
@other_responses({404: 'User not found'})
def user_all(id):
    """Retrieve all posts from a user"""
    user = db.session.get(User, id) or abort(404)
    return user.posts.select()


@posts.route('/posts/<int:id>', methods=['PUT'])
@authenticate(token_auth)
@body(update_post_schema)
@response(post_schema)
@other_responses({403: 'Not allowed to edit this post',
                  404: 'Post not found'})
def put(data, id):
    """Edit a post"""
    post = db.session.get(Post, id) or abort(404)
    if post.author != token_auth.current_user():
        abort(403)
    post.update(data)
    db.session.commit()
    return post


@posts.route('/posts/<int:id>', methods=['DELETE'])
@authenticate(token_auth)
@other_responses({403: 'Not allowed to delete the post'})
def delete(id):
    """Delete a post"""
    post = db.session.get(Post, id) or abort(404)
    if post.author != token_auth.current_user():
        abort(403)
    db.session.delete(post)
    db.session.commit()
    return '', 204


@posts.route('/feed', methods=['GET'])
@authenticate(token_auth)
@paginated_response(posts_schema, order_by=Post.timestamp,
                    order_direction='desc',
                    pagination_schema=DateTimePaginationSchema)
def feed():
    """Retrieve the user's post feed"""
    user = token_auth.current_user()
    return user.followed_posts_select()


@posts.route('/me/favorites', methods=['GET'])
@authenticate(token_auth)
@paginated_response(posts_schema, order_by=Post.timestamp,
                    order_direction='desc',
                    pagination_schema=DateTimePaginationSchema)
def my_favorites():
    """Retrieve the logged in user's favorite posts"""
    user = token_auth.current_user()
    return user.favorited.select()


@posts.route('/me/favorites/<int:id>', methods=['GET'])
@authenticate(token_auth)
@response(EmptySchema, status_code=204,
          description='Post is a favorite.')
@other_responses({404: 'Post is not a favorite'})
def is_favorite(id):
    """Check if a post is in the logged in user's favorites"""
    user = token_auth.current_user()
    post = db.session.get(Post, id) or abort(404)
    if not user.has_favorited(post):
        abort(404)
    return {}


@posts.route('/me/favorites/<int:id>', methods=['POST'])
@authenticate(token_auth)
@response(EmptySchema, status_code=204,
          description='Post added to favorites successfully.')
@other_responses({404: 'Post not found', 409: 'Post already in favorites.'})
def favorite(id):
    """Add a post to the logged in user's favorites"""
    user = token_auth.current_user()
    post = db.session.get(Post, id) or abort(404)
    if user.has_favorited(post):
        abort(409)
    user.favorite(post)
    db.session.commit()
    return {}


@posts.route('/me/favorites/<int:id>', methods=['DELETE'])
@authenticate(token_auth)
@response(EmptySchema, status_code=204,
          description='Post removed from favorites successfully.')
@other_responses({404: 'Post not found', 409: 'Post is not in favorites.'})
def unfavorite(id):
    """Remove a post from the logged in user's favorites"""
    user = token_auth.current_user()
    post = db.session.get(Post, id) or abort(404)
    if not user.has_favorited(post):
        abort(409)
    user.unfavorite(post)
    db.session.commit()
    return {}
