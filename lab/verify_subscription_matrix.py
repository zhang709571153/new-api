"""Real SQLite/MySQL/PostgreSQL budget tests and v3.7 -> v3.8 migrations."""
import hashlib
import json
from pathlib import Path
from verify_database_matrix import Matrix, ROOT


class SubscriptionMatrix(Matrix):
    def seed(self, engine, main_db, log_engine, log_db):
        super().seed(engine, main_db, log_engine, log_db)
        uid = self.sql(engine, main_db, "SELECT id FROM users WHERE username='matrix_member';")[0][0]
        self.sql(engine, main_db, "INSERT INTO subscription_plans(id,title,price_amount,total_amount) VALUES(9001,'migration-month',0,100000000);")
        self.sql(engine, main_db, f"INSERT INTO user_subscriptions(id,user_id,plan_id,amount_total,amount_used,start_time,end_time,status,source) VALUES(9001,{uid},9001,100000000,123456,1790200000,1890200000,'active','admin');")

    def snapshot(self, engine, main_db, log_engine, log_db):
        state = super().snapshot(engine, main_db, log_engine, log_db)
        state['subscriptions'] = self.sql(engine, main_db, 'SELECT id,user_id,plan_id,amount_total,amount_used,start_time,end_time,status FROM user_subscriptions ORDER BY id;')
        return state

    def verify_unique(self, engine, main_db):
        super().verify_unique(engine, main_db)
        assert self.sql(engine, main_db, 'SELECT weekly_amount,weekly_used,weekly_reset_at FROM user_subscriptions WHERE id=9001;') == [['0','0','0']]


def main():
    baseline = Path('C:/srv/realyu-newapi-releases/20260924-provider-2bc6a0e3/.lab/new-api-provider-release-r14.exe')
    candidate = ROOT / '.lab/staging/new-api-provider-r15-matrix.exe'
    expected = 'b6205244479ededa3d65166cad2348d1cb6bfa9ab325765e604670feaf0d71a7'
    assert hashlib.sha256(baseline.read_bytes()).hexdigest() == expected
    matrix = SubscriptionMatrix(ROOT/'lab/results/subscription-database-matrix.json')
    matrix.report.update(baseline='Realyu v3.7 released 2026-09-24', baseline_sha256=expected,
                        candidate_sha256=hashlib.sha256(candidate.read_bytes()).hexdigest())
    try:
        matrix.start_databases()
        for engine in ('sqlite','mysql','postgres'):
            for pattern in ('^TestWorkspaceProviderFlow$', '^TestWorkspaceSubscriptionBudgets$'):
                matrix.test_pattern = pattern
                matrix.team_test(engine)
            for scenario in ('fresh','release_upgrade'):
                matrix.scenario(engine, scenario, baseline, candidate)
        matrix.report['status']='PASS'
    except Exception as exc:
        matrix.report['status']='FAIL'
        matrix.report['error']=str(exc).replace(matrix.password,'[REDACTED]')
        print(matrix.report['error'],flush=True)
    finally:
        matrix.cleanup()
    print('SUBSCRIPTION_MATRIX', matrix.report['status'],flush=True)
    return matrix.report['status'] != 'PASS'


if __name__ == '__main__':
    raise SystemExit(main())
