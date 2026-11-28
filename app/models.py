from datetime import datetime, timezone
from hashlib import md5
from time import time
from typing import Optional
import jwt
import sqlalchemy as sa
import sqlalchemy.orm as so
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import app, db, login
import sqlite3
from sqlalchemy.engine import Engine

@sa.event.listens_for(Engine, 'connect')
def _set_sqlite_pragma(dbapi_connection, connection_record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA foreign_keys=ON')
        cursor.close()

followers = sa.Table(
    'followers',
    db.metadata,
    sa.Column('follower_id', sa.Integer, sa.ForeignKey('user.id'), primary_key=True),
    sa.Column('followed_id', sa.Integer, sa.ForeignKey('user.id'), primary_key=True),
)

post_likes = sa.Table(
    'post_likes',
    db.metadata,
    sa.Column(
        'user_id',
        sa.Integer,
        sa.ForeignKey('user.id', ondelete='CASCADE'),
        primary_key=True,
    ),
    sa.Column(
        'post_id',
        sa.Integer,
        sa.ForeignKey('post.id', ondelete='CASCADE'),
        primary_key=True,
    ),
    sa.Column('timestamp', sa.DateTime, default=lambda: datetime.now(timezone.utc)),
)

blocked_users = sa.Table(
    'blocked_users',
    db.metadata,
    sa.Column(
        'blocker_id',
        sa.Integer,
        sa.ForeignKey('user.id', ondelete='CASCADE'),
        primary_key=True,
    ),
    sa.Column(
        'blocked_id',
        sa.Integer,
        sa.ForeignKey('user.id', ondelete='CASCADE'),
        primary_key=True,
    ),
    sa.Column('timestamp', sa.DateTime, default=lambda: datetime.now(timezone.utc)),
)


class User(UserMixin, db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)
    username: so.Mapped[str] = so.mapped_column(
        sa.String(64), index=True, unique=True
    )
    email: so.Mapped[str] = so.mapped_column(
        sa.String(120), index=True, unique=True
    )
    password_hash: so.Mapped[Optional[str]] = so.mapped_column(sa.String(256))
    about_me: so.Mapped[Optional[str]] = so.mapped_column(sa.String(140))
    last_seen: so.Mapped[Optional[datetime]] = so.mapped_column(
        default=lambda: datetime.now(timezone.utc)
    )

    posts: so.WriteOnlyMapped['Post'] = so.relationship(
        back_populates='author', cascade='all, delete-orphan'
    )
    following: so.WriteOnlyMapped['User'] = so.relationship(
        secondary=followers,
        primaryjoin=(followers.c.follower_id == id),
        secondaryjoin=(followers.c.followed_id == id),
        back_populates='followers',
    )
    followers: so.WriteOnlyMapped['User'] = so.relationship(
        secondary=followers,
        primaryjoin=(followers.c.followed_id == id),
        secondaryjoin=(followers.c.follower_id == id),
        back_populates='following',
    )
    liked_posts: so.WriteOnlyMapped['Post'] = so.relationship(
        secondary=post_likes,
        back_populates='liked_by',
        passive_deletes=True,
    )
    blocking: so.WriteOnlyMapped['User'] = so.relationship(
        secondary=blocked_users,
        primaryjoin=(blocked_users.c.blocker_id == id),
        secondaryjoin=(blocked_users.c.blocked_id == id),
        back_populates='blocked_by',
        passive_deletes=True,
    )
    blocked_by: so.WriteOnlyMapped['User'] = so.relationship(
        secondary=blocked_users,
        primaryjoin=(blocked_users.c.blocked_id == id),
        secondaryjoin=(blocked_users.c.blocker_id == id),
        back_populates='blocking',
        passive_deletes=True,
    )

    def __repr__(self):
        return f'<User {self.username}>'

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def avatar(self, size):
        digest = md5(self.email.lower().encode('utf-8')).hexdigest()
        return f'https://www.gravatar.com/avatar/{digest}?d=identicon&s={size}'

    # followers
    def follow(self, user):
        if user != self and not self.is_following(user) and not self.has_block_with(user):
            self.following.add(user)

    def unfollow(self, user):
        if self.is_following(user):
            self.following.remove(user)

    def is_following(self, user):
        query = self.following.select().where(User.id == user.id)
        return db.session.scalar(query) is not None

    def followers_count(self):
        query = sa.select(sa.func.count()).select_from(
            self.followers.select().subquery()
        )
        return db.session.scalar(query)

    def following_count(self):
        query = sa.select(sa.func.count()).select_from(
            self.following.select().subquery()
        )
        return db.session.scalar(query)

    # block
    def block(self, user):
        if user == self:
            return
        if not self.is_blocking(user):
            self.blocking.add(user)
        self.unfollow(user)
        user.unfollow(self)

    def unblock(self, user):
        if self.is_blocking(user):
            self.blocking.remove(user)

    def is_blocking(self, user):
        query = self.blocking.select().where(User.id == user.id)
        return db.session.scalar(query) is not None

    def is_blocked_by(self, user):
        query = self.blocked_by.select().where(User.id == user.id)
        return db.session.scalar(query) is not None

    def has_block_with(self, user):
        return self.is_blocking(user) or self.is_blocked_by(user)

    def blocked_count(self):
        query = sa.select(sa.func.count()).select_from(
            self.blocking.select().subquery()
        )
        return db.session.scalar(query)

    # likes
    def like_post(self, post):
        if not self.has_liked_post(post):
            self.liked_posts.add(post)

    def unlike_post(self, post):
        if self.has_liked_post(post):
            self.liked_posts.remove(post)

    def has_liked_post(self, post):
        query = self.liked_posts.select().where(Post.id == post.id)
        return db.session.scalar(query) is not None

    # reposts
    def has_reposted(self, post):
        target = post.root_post()
        query = sa.select(Post).where(
            Post.user_id == self.id,
            Post.is_repost.is_(True),
            Post.repost_of_id == target.id,
            Post.body == '',
        )
        return db.session.scalar(query) is not None

    def following_posts(self):
        Author = so.aliased(User)
        Follower = so.aliased(User)
        OriginalPost = so.aliased(Post)
        blocked_ids = sa.select(blocked_users.c.blocked_id).where(
            blocked_users.c.blocker_id == self.id
        )
        blocker_ids = sa.select(blocked_users.c.blocker_id).where(
            blocked_users.c.blocked_id == self.id
        )
        return (
            sa.select(Post)
            .join(Post.author.of_type(Author))
            .join(Author.followers.of_type(Follower), isouter=True)
            .outerjoin(OriginalPost, Post.repost_of_id == OriginalPost.id)
            .where(
                sa.or_(
                    Follower.id == self.id,
                    Author.id == self.id,
                ),
                Author.id.not_in(blocked_ids),
                Author.id.not_in(blocker_ids),
                sa.or_(
                    Post.repost_of_id.is_(None),
                    sa.and_(
                        OriginalPost.user_id.not_in(blocked_ids),
                        OriginalPost.user_id.not_in(blocker_ids),
                    ),
                ),
            )
            .group_by(Post)
            .order_by(Post.timestamp.desc())
        )

    def get_reset_password_token(self, expires_in=600):
        return jwt.encode(
            {'reset_password': self.id, 'exp': time() + expires_in},
            app.config['SECRET_KEY'],
            algorithm='HS256',
        )

    @staticmethod
    def verify_reset_password_token(token):
        try:
            user_id = jwt.decode(
                token, app.config['SECRET_KEY'], algorithms=['HS256']
            )['reset_password']
        except Exception:
            return None
        return db.session.get(User, user_id)


@login.user_loader
def load_user(id):
    return db.session.get(User, int(id))


class Post(db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)
    body: so.Mapped[str] = so.mapped_column(sa.String(140), default='')
    timestamp: so.Mapped[datetime] = so.mapped_column(
        index=True, default=lambda: datetime.now(timezone.utc)
    )
    edited_at: so.Mapped[Optional[datetime]] = so.mapped_column(nullable=True)
    user_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey(User.id), index=True)

    is_repost: so.Mapped[bool] = so.mapped_column(default=False)
    repost_of_id: so.Mapped[Optional[int]] = so.mapped_column(
        sa.ForeignKey('post.id', ondelete='SET NULL'), index=True, nullable=True
    )

    author: so.Mapped[User] = so.relationship(back_populates='posts')
    liked_by: so.WriteOnlyMapped[User] = so.relationship(
        secondary=post_likes,
        back_populates='liked_posts',
        passive_deletes=True,
    )
    repost_of: so.Mapped[Optional['Post']] = so.relationship(
        'Post', remote_side=[id], back_populates='reposts'
    )
    reposts: so.WriteOnlyMapped['Post'] = so.relationship(
        'Post', back_populates='repost_of', passive_deletes=True
    )

    def __repr__(self):
        return f'<Post {self.body}>'

    def root_post(self):
        if self.is_repost and not self.body and self.repost_of is not None:
            return self.repost_of
        return self

    def likes_count(self):
        query = sa.select(sa.func.count()).select_from(
            self.liked_by.select().subquery()
        )
        return db.session.scalar(query)

    def reposts_count(self):
        target = self.root_post()
        query = sa.select(sa.func.count()).select_from(Post).where(
            Post.repost_of_id == target.id
        )
        return db.session.scalar(query)
