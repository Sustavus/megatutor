import os

os.environ['DATABASE_URL'] = 'sqlite://'

from datetime import datetime, timezone, timedelta
import unittest
from app import app, db
from app.models import User, Post


class MicroblogFeaturesCase(unittest.TestCase):
    def setUp(self):
        self.app_context = app.app_context()
        self.app_context.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_password_hashing_and_avatar(self):
        u = User(username='susan', email='susan@example.com')
        u.set_password('cat')
        self.assertFalse(u.check_password('dog'))
        self.assertTrue(u.check_password('cat'))
        self.assertIn('gravatar.com/avatar/', u.avatar(128))

    def test_follow_and_block(self):
        u1 = User(username='john', email='john@example.com')
        u2 = User(username='susan', email='susan@example.com')
        db.session.add_all([u1, u2])
        db.session.commit()

        u1.follow(u2)
        u2.follow(u1)
        db.session.commit()
        self.assertTrue(u1.is_following(u2))
        self.assertTrue(u2.is_following(u1))

        # Blocking breaks follow in both directions
        u1.block(u2)
        db.session.commit()
        self.assertTrue(u1.is_blocking(u2))
        self.assertTrue(u2.is_blocked_by(u1))
        self.assertFalse(u1.is_following(u2))
        self.assertFalse(u2.is_following(u1))

        # Cannot follow while blocked
        u2.follow(u1)
        db.session.commit()
        self.assertFalse(u2.is_following(u1))

        u1.unblock(u2)
        db.session.commit()
        self.assertFalse(u1.is_blocking(u2))

    def test_likes(self):
        u1 = User(username='john', email='john@example.com')
        u2 = User(username='susan', email='susan@example.com')
        p = Post(body='Hello world', author=u1)
        db.session.add_all([u1, u2, p])
        db.session.commit()

        self.assertEqual(p.likes_count(), 0)
        u2.like_post(p)
        u2.like_post(p)  # idempotent
        db.session.commit()
        self.assertTrue(u2.has_liked_post(p))
        self.assertEqual(p.likes_count(), 1)

        u2.unlike_post(p)
        db.session.commit()
        self.assertFalse(u2.has_liked_post(p))
        self.assertEqual(p.likes_count(), 0)

    def test_reposts_and_following_posts_with_blocks(self):
        u1 = User(username='john', email='john@example.com')
        u2 = User(username='susan', email='susan@example.com')
        u3 = User(username='mary', email='mary@example.com')
        db.session.add_all([u1, u2, u3])

        now = datetime.now(timezone.utc)
        p_susan = Post(body='Susan post', author=u2, timestamp=now + timedelta(seconds=1))
        p_mary = Post(body='Mary post', author=u3, timestamp=now + timedelta(seconds=2))
        db.session.add_all([p_susan, p_mary])
        db.session.commit()

        u1.follow(u2)
        u1.follow(u3)
        db.session.commit()

        # u2 reposts u3's post
        repost_p = Post(
            body='',
            author=u2,
            is_repost=True,
            repost_of=p_mary,
            timestamp=now + timedelta(seconds=3),
        )
        db.session.add(repost_p)
        db.session.commit()
        self.assertEqual(p_mary.reposts_count(), 1)
        self.assertTrue(u2.has_reposted(p_mary))

        feed_before = db.session.scalars(u1.following_posts()).all()
        self.assertEqual(feed_before, [repost_p, p_mary, p_susan])

        # u1 blocks u3 -> hides u3's original post AND u2's repost of u3
        u1.block(u3)
        db.session.commit()
        feed_after = db.session.scalars(u1.following_posts()).all()
        self.assertEqual(feed_after, [p_susan])


if __name__ == '__main__':
    unittest.main(verbosity=2)
