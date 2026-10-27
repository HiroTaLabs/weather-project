from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models

class CustomUserManager(BaseUserManager):
    """Create users for the custom email-based user model."""
    def create_user(self, email, username, password, **extra_fields):
        """Create and save a regular user with a normalized email address.

        Args:
            email: The user's email address, used as the login identifier.
            username: The user's unique username.
            password: The raw password, which is hashed before storage.
            **extra_fields: Additional model fields to set on the user.

        Raises:
            ValueError: If the email address or username is missing.

        Returns:
            The newly created user instance.
        """
        if not email:
            raise ValueError("the email must be set sweetheart")
        if not username:
            raise ValueError("the username must be set sweetheart")
        email = self.normalize_email(email)
        user = self.model(email=email, username=username, **extra_fields)
        user.set_password(password)
        user.save()
        return user
    
    def create_superuser(self, email, username, password, **extra_fields):
        """Create and save a superuser with required administrative privileges.

        Args:
            email: The superuser's email address.
            username: The superuser's unique username.
            password: The raw password, which is hashed before storage.
            **extra_fields: Additional model fields to set on the superuser.

        Raises:
            ValueError: If email or username is missing, or if the resulting
                user is not staff, a superuser, or verified.

        Returns:
            The newly created superuser instance.
        """
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_verified", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("superuser must have is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("superuser must have is_superuser=True")
        if extra_fields.get("is_verified") is not True:
            raise ValueError("superuser must have is_verified=True")
        return self.create_user(email, username, password, **extra_fields)

class CustomUser(AbstractUser):
    """Custom user model that uses email as the authentication identifier.

    Usernames remain available as unique display names, while each account
    must have a unique email address.
    """
    username_validator = UnicodeUsernameValidator()
    
    username = models.CharField(
        "username",
        max_length=150,
        unique=True,
        help_text=
            "Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only."
        ,
        validators=[username_validator],
        error_messages={
            "unique": "A user with that username already exists.",
        },
    )
    email = models.EmailField("email address", unique=True)
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]
    
    create_at = models.DateTimeField(auto_now_add=True)
    update_at = models.DateTimeField(auto_now=True)
    
    objects=CustomUserManager()
    
    def __str__(self):
        return self.username
