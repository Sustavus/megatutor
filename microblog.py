import sqlalchemy as sa
import sqlalchemy.orm as so
from app import app, db
from app.models import User, Post, followers, post_likes, blocked_users


@app.shell_context_processor
def make_shell_context():
    return {
        'sa': sa,
        'so': so,
        'db': db,
        'User': User,
        'Post': Post,
        'followers': followers,
        'post_likes': post_likes,
        'blocked_users': blocked_users,
    }
