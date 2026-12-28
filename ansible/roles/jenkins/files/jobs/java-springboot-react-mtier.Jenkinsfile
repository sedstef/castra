// Petclinix Java backend, 4 layers: compile, test, structure, code quality.
// Each layer is its own stage, so a failed build shows which layer caught it.
pipeline {
    agent { label 'kubernetes' }
    options {
        // the first stage checks out the application, there is no SCM behind this job
        disableConcurrentBuilds()
        timeout(time: 45, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }
    stages {
        stage('Checkout') {
            steps {
                git branch: 'main', url: 'https://github.com/petclinix/java-springboot-react-mtier.git'
            }
        }
        stage('Compile') {
            steps {
                dir('backend') {
                    sh './mvnw -B -ntp clean test-compile'
                }
            }
        }
        stage('Test') {
            steps {
                dir('backend') {
                    // unit + integration tests, coverage check (JaCoCo); the
                    // architecture rules have their own stage
                    sh "./mvnw -B -ntp verify '-Dtest=!ArchitectureTest'"
                }
            }
            post {
                always {
                    junit 'backend/target/surefire-reports/TEST-*.xml'
                }
            }
        }
        stage('Structure') {
            steps {
                dir('backend') {
                    // ArchUnit rules; the classes are already compiled
                    sh './mvnw -B -ntp surefire:test -Dtest=ArchitectureTest'
                }
            }
            post {
                always {
                    junit 'backend/target/surefire-reports/TEST-*ArchitectureTest.xml'
                }
            }
        }
        stage('Code quality') {
            steps {
                dir('backend') {
                    withSonarQubeEnv('SonarQube') {
                        // Full plugin coordinates: the project doesn't declare
                        // the scanner and Maven can't resolve the "sonar"
                        // prefix by default. qualitygate.wait: the stage fails
                        // if the quality gate does.
                        sh '''
                            ./mvnw -B -ntp org.sonarsource.scanner.maven:sonar-maven-plugin:5.9.0.7382:sonar \
                              -Dsonar.projectKey=java-springboot-react-mtier \
                              -Dsonar.projectName=java-springboot-react-mtier \
                              -Dsonar.qualitygate.wait=true
                        '''
                    }
                }
            }
        }
    }
}
