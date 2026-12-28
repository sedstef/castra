// Smoke test: Jenkins can start an agent pod, and the pod has the tools the
// other pipelines need.
pipeline {
    agent { label 'kubernetes' }
    options {
        timeout(time: 10, unit: 'MINUTES')
    }
    stages {
        stage('Verify agent') {
            steps {
                sh 'hostname; id; cat /etc/os-release; java -version; git --version'
            }
        }
        stage('Verify SonarQube access') {
            steps {
                withSonarQubeEnv('SonarQube') {
                    // -u from stdin (-K -), so the token is not on the command line
                    sh '''
                        printf 'user = "%s:"\\n' "$SONAR_AUTH_TOKEN" \
                          | curl -fsS -K - "$SONAR_HOST_URL/api/authentication/validate" \
                          | grep '"valid":true'
                    '''
                }
            }
        }
    }
}
