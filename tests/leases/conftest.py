import pytest
from django.contrib.auth import get_user_model


@pytest.fixture
def landlord():
    return get_user_model().objects.create_user(line_subject="landlord")


@pytest.fixture
def tenant():
    return get_user_model().objects.create_user(line_subject="tenant")


@pytest.fixture
def another_user():
    return get_user_model().objects.create_user(line_subject="another-user")
