use sqlx::{AssertSqlSafe, PgPool, Postgres, QueryBuilder, SqlSafeStr};
use uuid::Uuid;

/// SQLx 0.9: `#[derive(sqlx::Type)]` automatically implements `PgHasArrayType`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, sqlx::Type)]
#[sqlx(type_name = "incident_status", rename_all = "snake_case")]
pub enum IncidentStatus {
    Open,
    Mitigated,
    Resolved,
}

/// Static `&'static str` satisfies `SqlSafeStr` directly in SQLx 0.9.
pub fn build_static_lookup(id: Uuid) -> sqlx::query::Query<'static, Postgres, sqlx::postgres::PgArguments> {
    const SQL: &str = "SELECT id, status FROM incidents WHERE id = $1";
    sqlx::query(SQL).bind(id)
}

/// Dynamic table/order clauses must be allowlisted and wrapped in `sqlx::AssertSqlSafe`.
pub fn build_allowlisted_sort_query(sort_column: &str) -> Result<AssertSqlSafe<String>, &'static str> {
    let safe_col = match sort_column {
        "created_at" => "created_at",
        "severity" => "severity",
        "service" => "service",
        _ => return Err("unsupported sort column"),
    };
    Ok(AssertSqlSafe(format!(
        "SELECT id, service, severity FROM incidents ORDER BY {safe_col} DESC LIMIT $1"
    )))
}

pub fn accept_sql_safe<S: SqlSafeStr>(sql: S) -> String {
    sql.into_sql_str().as_str().to_owned()
}

pub async fn fetch_ids_with_status(
    pool: &PgPool,
    statuses: &[IncidentStatus],
) -> Result<Vec<Uuid>, sqlx::Error> {
    let mut qb: QueryBuilder<Postgres> =
        QueryBuilder::new("SELECT id FROM incidents WHERE status = ANY(");
    qb.push_bind(statuses);
    qb.push(")");
    let rows: Vec<(Uuid,)> = qb.build_query_as().fetch_all(pool).await?;
    Ok(rows.into_iter().map(|(id,)| id).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use sqlx::postgres::PgHasArrayType;

    #[test]
    fn sqlx_09_sql_safe_and_array_type_compile() -> Result<(), &'static str> {
        let _array_info = <IncidentStatus as PgHasArrayType>::array_type_info();
        let safe = build_allowlisted_sort_query("severity")?;
        let rendered = accept_sql_safe(safe);
        assert!(rendered.contains("ORDER BY severity DESC"));
        assert!(build_allowlisted_sort_query("1; DROP TABLE incidents").is_err());
        let _q = build_static_lookup(Uuid::now_v7());
        Ok(())
    }
}
