use argon2::{
    Argon2, PasswordHasher, PasswordVerifier,
    password_hash::phc::PasswordHash,
};
use jsonwebtoken::{
    Algorithm, DecodingKey, EncodingKey, Header, Validation, dangerous, decode, encode,
};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum SecurityError {
    #[error("password hashing failed: {0}")]
    Hash(String),
    #[error("invalid password hash format: {0}")]
    ParseHash(String),
    #[error("token operation failed: {0}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SessionClaims {
    pub sub: String,
    pub iss: String,
    pub aud: String,
    pub exp: usize,
}

/// Argon2 0.6: `hash_password(pw)` auto-generates salt when `features = ["alloc", "getrandom"]`.
pub fn hash_user_password(password: &SecretString) -> Result<String, SecurityError> {
    let argon2 = Argon2::default();
    let phc = argon2
        .hash_password(password.expose_secret().as_bytes())
        .map_err(|e| SecurityError::Hash(e.to_string()))?;
    Ok(phc.to_string())
}

/// Argon2 0.6: parses via `argon2::password_hash::phc::PasswordHash`.
pub fn verify_user_password(password: &SecretString, encoded_phc: &str) -> Result<bool, SecurityError> {
    let parsed = PasswordHash::new(encoded_phc)
        .map_err(|e| SecurityError::ParseHash(e.to_string()))?;
    Ok(Argon2::default()
        .verify_password(password.expose_secret().as_bytes(), &parsed)
        .is_ok())
}

/// jsonwebtoken 12 (`aws_lc_rs` backend): explicit algorithm, issuer, and audience validation.
pub fn issue_session_jwt(claims: &SessionClaims, secret: &SecretString) -> Result<String, SecurityError> {
    let header = Header::new(Algorithm::HS256);
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())?;
    Ok(encode(&header, claims, &key)?)
}

pub fn verify_session_jwt(
    token: &str,
    secret: &SecretString,
    expected_iss: &str,
    expected_aud: &str,
) -> Result<SessionClaims, SecurityError> {
    let mut validation = Validation::new(Algorithm::HS256);
    validation.set_issuer(&[expected_iss]);
    validation.set_audience(&[expected_aud]);
    validation.validate_exp = true;
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())?;
    Ok(decode::<SessionClaims>(token, &key, &validation)?.claims)
}

/// jsonwebtoken 12: unverified header/claim inspection lives under `dangerous::insecure_decode`.
pub fn inspect_unverified_subject(token: &str) -> Result<String, SecurityError> {
    let data = dangerous::insecure_decode::<SessionClaims>(token)?;
    Ok(data.claims.sub)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn argon2_06_and_jsonwebtoken_12_roundtrip() -> Result<(), SecurityError> {
        let pw = SecretString::from("correct-horse-battery-2026".to_owned());
        let hash = hash_user_password(&pw)?;
        assert!(verify_user_password(&pw, &hash)?);
        let wrong = SecretString::from("wrong-password".to_owned());
        assert!(!verify_user_password(&wrong, &hash)?);

        let jwt_secret = SecretString::from("super-secret-signing-key-32-bytes".to_owned());
        let claims = SessionClaims {
            sub: "usr_01".to_owned(),
            iss: "sakae-auth".to_owned(),
            aud: "sakae-web".to_owned(),
            exp: 4_102_444_800,
        };
        let token = issue_session_jwt(&claims, &jwt_secret)?;
        assert_eq!(inspect_unverified_subject(&token)?, "usr_01");
        let verified = verify_session_jwt(&token, &jwt_secret, "sakae-auth", "sakae-web")?;
        assert_eq!(verified, claims);
        Ok(())
    }
}
